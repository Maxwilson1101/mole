import Lean

/-!
# CheckMole: Reproducible Kernel-Level Verifier for Mole Lean 4 Runs

Compiled executable (`lake build checkmole`) run by per-run Lean Makefiles and audited by `.agents/skills/lean4-verify/scripts/audit_lean.py`:

  checkmole <ModuleName> [--no-witness-check]

Verifies four deterministic invariants directly from compiled `.olean` artifacts:
1. KERNEL REPLAY: Replays every project constant (`MoleCore.*` and `<ModuleName>`)
   into a fresh kernel environment on top of pinned dependencies (`Mathlib`, `Init`, `Std`),
   rejecting unsafe/partial declarations and name collisions.
2. AXIOM ALLOWLIST: Walks transitive constant dependencies of every declared theorem
   directly in the kernel-replayed environment. Only `propext`, `Classical.choice`, and
   `Quot.sound` are allowed (`sorryAx`, synthetic `*.native_decide.ax_*`, `Lean.ofReduceBool`,
   `Lean.trustCompiler`, and custom `axiom` declarations are rejected).
3. HIGH-QUALITY NON-VACUITY WITNESS: Unless `--no-witness-check` is passed, requires at
   least one verified `witness_*` / `*non_vacuous*` theorem whose conclusion is not trivial
   `True` and that is coupled either to a main theorem in `<ModuleName>` (application-coupled)
   or to an existential (`Exists`/`Sigma`) over `MoleCore` / `<ModuleName>` definitions.
4. STRUCTURED OUTPUT & EXIT CODES:
   - Exit 0: ACCEPTED (prints single-line JSON report on stdout).
   - Exit 1: REJECTED (prints single-line JSON report with `reason` class on stdout).
   - Exit 3: INFRA_FAULT (missing `.olean`, broken environment, bad arguments).
-/

open Lean

namespace CheckMole

def allowedAxioms : List Name := [``propext, ``Classical.choice, ``Quot.sound]

def reservedRoot : Name := `CheckMole

def isProject (entryMod : Name) (m : Name) : Bool :=
  m.getRoot == `MoleCore || m == entryMod || entryMod.isPrefixOf m

def sameTheorem (c l : ConstantInfo) : Bool :=
  match c, l with
  | .thmInfo c, .thmInfo l => c.levelParams == l.levelParams && c.type == l.type
  | _, _ => false

structure WalkState where
  seen : NameSet := {}
  axioms : Array Name := #[]
  missing : Array Name := #[]

partial def walkAxioms (find : Name → Option ConstantInfo) (n : Name) :
    StateM WalkState Unit := do
  if (← get).seen.contains n then return
  modify fun s => { s with seen := s.seen.insert n }
  match find n with
  | none => modify fun s => { s with missing := s.missing.push n }
  | some ci =>
    if ci matches .axiomInfo _ then
      modify fun s => { s with axioms := s.axioms.push n }
    for c in ci.getUsedConstantsAsSet do
      walkAxioms find c

def stripForalls : Expr → Expr
  | .forallE _ _ b _ => stripForalls b
  | .mdata _ b => stripForalls b
  | e => e

def containsSubstring (s sub : String) : Bool :=
  (s.splitOn sub).length > 1

def isWitnessName (n : Name) : Bool :=
  match n with
  | .str _ last =>
    let low := last.toLower
    low.startsWith "witness" || containsSubstring low "non_vacuous"
  | _ => false

def isUserTheorem (mod : Name) (c : ConstantInfo) : Bool :=
  match c with
  | .thmInfo _ =>
    !c.name.isInternal &&
    !c.name.isInternalDetail &&
    !(match c.name with
      | .str _ s => s.startsWith "_" || s.startsWith "match_" || s.startsWith "proof_"
      | _ => false) &&
    !reservedRoot.isPrefixOf c.name &&
    (mod.isPrefixOf c.name || c.name.getRoot != `MoleCore)
  | _ => false

def jsonEscape (s : String) : String :=
  s.foldl (fun acc ch =>
    match ch with
    | '\\' => acc ++ "\\\\"
    | '"' => acc ++ "\\\""
    | '\n' => acc ++ "\\n"
    | '\r' => acc ++ "\\r"
    | '\t' => acc ++ "\\t"
    | c => acc.push c) ""

def jsonStr (s : String) : String := s!"\"{jsonEscape s}\""

def jsonStrArray (xs : List String) : String :=
  "[" ++ String.intercalate ", " (xs.map jsonStr) ++ "]"

def emitReject (modStr cls msg : String) : IO UInt32 := do
  IO.println s!"\{\"status\": \"rejected\", \"reason\": {jsonStr cls}, \"module\": {jsonStr modStr}, \"message\": {jsonStr msg}}"
  return 1

def emitFault (msg : String) : IO UInt32 := do
  IO.eprintln s!"CHECKMOLE FAULT: {msg}"
  return 3

structure TheoremAudit where
  name : Name
  axioms : List Name
  isWitness : Bool
  applicationCoupled : Bool
  domainCoupled : Bool
  trivialBody : Bool

def auditToJson (t : TheoremAudit) : String :=
  s!"\{\"name\": {jsonStr t.name.toString}, \"axioms\": {jsonStrArray (t.axioms.map Name.toString)}, \"is_witness\": {t.isWitness}, \"application_coupled\": {t.applicationCoupled}, \"domain_coupled\": {t.domainCoupled}}"

unsafe def runCheck (modStr : String) (requireWitness : Bool) : IO UInt32 := do
  initSearchPath (← findSysroot)
  let mod := modStr.toName
  let full ← try
      importModules #[{ module := mod }] {} (trustLevel := 0)
    catch e =>
      return ← emitFault s!"failed to import compiled module {modStr}: {e}"

  let names := full.header.moduleNames
  let some modIdx := names.idxOf? mod
    | return ← emitFault s!"module {modStr} not found in imported header"

  -- Collect external (non-project) imports needed as the base environment.
  let mut baseImports : Array Import := #[]
  let mut baseSeen : NameSet := {}
  let mut projectModules : Array Name := #[]
  for i in [0:names.size] do
    let m := names[i]!
    if isProject mod m then
      projectModules := projectModules.push m
      let d := full.header.moduleData[i]!
      for imp in d.imports do
        if !isProject mod imp.module && !baseSeen.contains imp.module then
          baseSeen := baseSeen.insert imp.module
          baseImports := baseImports.push { module := imp.module }

  let baseEnv ← try
      importModules baseImports {} (trustLevel := 0)
    catch e =>
      return ← emitFault s!"failed to import base dependencies for {modStr}: {e}"
  let baseKernel := baseEnv.toKernelEnv

  -- Collect all project constants and reject reserved-name or base-library collisions.
  let mut projConsts : Std.HashMap Name ConstantInfo := {}
  for i in [0:names.size] do
    let m := names[i]!
    if isProject mod m then
      let d := full.header.moduleData[i]!
      for c in d.constants do
        if reservedRoot.isPrefixOf c.name then
          return ← emitReject modStr "reserved-name" s!"{m} declares reserved name {c.name}"
        let isCompilerUnsafeRec := match c.name with | .str _ "_unsafe_rec" => true | _ => false
        if !isCompilerUnsafeRec && ((c matches .opaqueInfo _) || c.isPartial || c.isUnsafe) then
          return ← emitReject modStr "unsafe-or-partial" s!"{m} declares unsafe, partial, or opaque constant {c.name}"
        if let some l := baseKernel.find? c.name then
          if sameTheorem c l then
            continue
          return ← emitReject modStr "redeclares" s!"{m} redeclares library constant {c.name}"
        projConsts := projConsts.insert c.name c

  -- 1. KERNEL REPLAY of every project constant on top of pinned dependencies.
  let kenv ← try
      baseKernel.replay projConsts
    catch e =>
      return ← emitReject modStr "kernel" s!"kernel replay refused declaration under {modStr}: {e}"

  let checked (n : Name) : Option ConstantInfo := do
    let ci ← kenv.find? n
    if let some orig := projConsts[n]? then
      if orig.isUnsafe || orig.isPartial || (orig matches .opaqueInfo _) then none else some ci
    else
      some ci

  -- 2. COLLECT USER THEOREMS declared in the entry module.
  let entryData := full.header.moduleData[modIdx]!
  let mut entryTheorems : Array ConstantInfo := #[]
  for c in entryData.constants do
    if isUserTheorem mod c then
      entryTheorems := entryTheorems.push c

  if entryTheorems.isEmpty then
    return ← emitReject modStr "no-theorem" s!"module {modStr} declares no theorems"

  let mainNames : NameSet :=
    entryTheorems.foldl (fun acc c =>
      if isWitnessName c.name then acc else acc.insert c.name) {}

  -- 3. TRANSITIVE AXIOM WALK + WITNESS QUALITY AUDIT.
  let mut audits : Array TheoremAudit := #[]
  for c in entryTheorems do
    let some ci := checked c.name
      | return ← emitReject modStr "kernel" s!"theorem {c.name} was not accepted by kernel replay (unsafe or partial)"
    let .thmInfo thm := ci
      | return ← emitReject modStr "kernel" s!"{c.name} is not a theorem after kernel replay"
    let (_, w) := (walkAxioms checked c.name).run {}
    unless w.missing.isEmpty do
      return ← emitReject modStr "kernel" s!"{c.name} depends on unverified/unsafe constants: {w.missing.toList}"
    if w.axioms.contains ``sorryAx then
      return ← emitReject modStr "sorry" s!"{c.name} depends on sorryAx"
    let disallowed := w.axioms.filter (!allowedAxioms.contains ·)
    unless disallowed.isEmpty do
      return ← emitReject modStr "axiom" s!"{c.name} depends on disallowed axioms: {disallowed.toList}"

    let isWit := isWitnessName c.name
    let body := stripForalls thm.type
    let trivialBody := body == mkConst ``True
    let valConsts := thm.value.getUsedConstants
    let typeConsts := thm.type.getUsedConstants
    let appCoupled := valConsts.any (fun n => mainNames.contains n)
    let hasExistential := typeConsts.any (fun n => n == ``Exists || n == ``Sigma || n == ``PSigma || n == ``Subtype)
    let refsProjectDomain := typeConsts.any (fun n =>
      n.getRoot == `MoleCore || (projConsts.contains n && n != c.name))
    let domCoupled := hasExistential && refsProjectDomain

    audits := audits.push {
      name := c.name
      axioms := w.axioms.toList
      isWitness := isWit
      applicationCoupled := appCoupled
      domainCoupled := domCoupled
      trivialBody := trivialBody
    }

  let witnesses := audits.filter (·.isWitness)
  if requireWitness then
    if witnesses.isEmpty then
      return ← emitReject modStr "no-witness" s!"module {modStr} must declare at least one witness_* / *non_vacuous* theorem (or pass --no-witness-check)"
    for wit in witnesses do
      if wit.trivialBody then
        return ← emitReject modStr "slop-witness" s!"witness theorem {wit.name} concludes trivial True"
    let substantive := witnesses.filter (fun w => !w.trivialBody && (w.applicationCoupled || w.domainCoupled))
    if substantive.isEmpty then
      return ← emitReject modStr "slop-witness" s!"no witness theorem in {modStr} couples to a main theorem or an existential over MoleCore/project definitions"

  let theoremsJson := "[" ++ String.intercalate ", " (audits.toList.map auditToJson) ++ "]"
  let witnessNames := witnesses.toList.map (fun w => w.name.toString)
  let appCoupledNames := (witnesses.filter (·.applicationCoupled)).toList.map (fun w => w.name.toString)
  let domCoupledNames := (witnesses.filter (·.domainCoupled)).toList.map (fun w => w.name.toString)
  let projModNames := projectModules.toList.map Name.toString

  IO.println s!"\{\"status\": \"accepted\", \"module\": {jsonStr modStr}, \"project_modules\": {jsonStrArray projModNames}, \"theorems\": {theoremsJson}, \"witnesses\": {jsonStrArray witnessNames}, \"application_coupled_witnesses\": {jsonStrArray appCoupledNames}, \"domain_coupled_witnesses\": {jsonStrArray domCoupledNames}}"
  return 0

end CheckMole

unsafe def main (args : List String) : IO UInt32 := do
  match args with
  | [modStr] => CheckMole.runCheck modStr true
  | [modStr, "--no-witness-check"] => CheckMole.runCheck modStr false
  | ["--no-witness-check", modStr] => CheckMole.runCheck modStr false
  | _ => CheckMole.emitFault "usage: checkmole <ModuleName> [--no-witness-check]"
