// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity >=0.8.0;

import {Script, console2} from "forge-std/Script.sol";
import {Mailbox} from "hyperlane/Mailbox.sol";
import {MerkleTreeHook} from "hyperlane/hooks/MerkleTreeHook.sol";
import {ValidatorAnnounce} from "hyperlane/isms/multisig/ValidatorAnnounce.sol";
import {DomainRoutingIsm} from "hyperlane/isms/routing/DomainRoutingIsm.sol";
import {StaticMerkleRootMultisigIsm} from "hyperlane/isms/multisig/StaticMultisigIsm.sol";
import {StaticAggregationIsm} from "hyperlane/isms/aggregation/StaticAggregationIsm.sol";
import {Message} from "hyperlane/libs/Message.sol";
import {MerkleLib} from "hyperlane/libs/Merkle.sol";
import {CheckpointLib} from "hyperlane/libs/CheckpointLib.sol";
import {TypeCasts} from "hyperlane/libs/TypeCasts.sol";
import {TestWarpBridge} from "../src/TestWarpBridge.sol";

/// @title DeploySmoke
/// @notice Runs non-broadcast on-chain wiring and cryptographic ISM verification checks against live eth-pos.
contract DeploySmoke is Script {
    using Message for bytes;
    using TypeCasts for address;

    uint32 internal constant ETH_DOMAIN = 991111;
    uint32 internal constant COSMOS_DOMAIN = 133717;

    struct Env {
        address deployer;
        Mailbox mailbox;
        MerkleTreeHook merkleHook;
        address protocolFee;
        ValidatorAnnounce va;
        DomainRoutingIsm routingIsm;
        StaticMerkleRootMultisigIsm merkleIsm;
        address msgIdIsm;
        StaticAggregationIsm aggIsm;
        TestWarpBridge bridge;
    }

    function run() external {
        string memory addrJson = vm.readFile("../../runtime/addresses/eth.json");
        string memory keysJson = vm.readFile("../../scripts/testbed_keys.json");

        Env memory e = Env({
            deployer: vm.parseJsonAddress(addrJson, ".deployer"),
            mailbox: Mailbox(vm.parseJsonAddress(addrJson, ".mailbox")),
            merkleHook: MerkleTreeHook(vm.parseJsonAddress(addrJson, ".merkleTreeHook")),
            protocolFee: vm.parseJsonAddress(addrJson, ".protocolFee"),
            va: ValidatorAnnounce(vm.parseJsonAddress(addrJson, ".validatorAnnounce")),
            routingIsm: DomainRoutingIsm(vm.parseJsonAddress(addrJson, ".domainRoutingIsm")),
            merkleIsm: StaticMerkleRootMultisigIsm(vm.parseJsonAddress(addrJson, ".merkleRootMultisigIsm")),
            msgIdIsm: vm.parseJsonAddress(addrJson, ".messageIdMultisigIsm"),
            aggIsm: StaticAggregationIsm(vm.parseJsonAddress(addrJson, ".staticAggregationIsm")),
            bridge: TestWarpBridge(vm.parseJsonAddress(addrJson, ".testWarpBridge"))
        });

        _checkWiring(e, keysJson);
        _checkDispatch(e);
        _checkIsmCrypto(e, keysJson);

        console2.log("[PASS] All Ethereum deployment wiring and ISM cryptographic smoke tests passed.");
    }

    function _checkWiring(Env memory e, string memory keysJson) internal view {
        require(e.mailbox.localDomain() == ETH_DOMAIN, "SMOKE: bad localDomain");
        require(e.mailbox.owner() == e.deployer, "SMOKE: bad mailbox owner");
        require(address(e.mailbox.defaultIsm()) == address(e.routingIsm), "SMOKE: bad defaultIsm");
        require(address(e.mailbox.defaultHook()) == e.protocolFee, "SMOKE: bad defaultHook");
        require(address(e.mailbox.requiredHook()) == address(e.merkleHook), "SMOKE: bad requiredHook");

        require(address(e.va.mailbox()) == address(e.mailbox), "SMOKE: bad VA mailbox");
        require(e.va.localDomain() == ETH_DOMAIN, "SMOKE: bad VA localDomain");

        address expVal0 = vm.parseJsonAddress(keysJson, ".cosmos.validators_sorted[0].address");
        address expVal1 = vm.parseJsonAddress(keysJson, ".cosmos.validators_sorted[1].address");
        address expVal2 = vm.parseJsonAddress(keysJson, ".cosmos.validators_sorted[2].address");

        (address[] memory vals, uint8 threshold) = e.merkleIsm.validatorsAndThreshold("");
        require(threshold == 2, "SMOKE: bad merkleIsm threshold");
        require(vals.length == 3, "SMOKE: bad merkleIsm validator count");
        require(vals[0] == expVal0 && vals[1] == expVal1 && vals[2] == expVal2, "SMOKE: bad validator set");

        (address[] memory aggMods, uint8 aggThreshold) = e.aggIsm.modulesAndThreshold("");
        require(aggThreshold == 1 && aggMods.length == 2, "SMOKE: bad aggregationIsm");
        require(aggMods[0] == address(e.merkleIsm) && aggMods[1] == e.msgIdIsm, "SMOKE: bad aggregation modules");

        require(address(e.routingIsm.module(COSMOS_DOMAIN)) == address(e.merkleIsm), "SMOKE: bad routing module");
    }

    function _checkDispatch(Env memory e) internal {
        uint32 nonceBefore = e.mailbox.nonce();
        uint32 countBefore = e.merkleHook.count();

        vm.prank(e.deployer);
        e.bridge.sendToCosmos(COSMOS_DOMAIN, bytes32(uint256(0x1234)), bytes32(uint256(0x5678)), 1000);

        require(e.mailbox.nonce() == nonceBefore + 1, "SMOKE: nonce did not increment by 1");
        require(e.merkleHook.count() == countBefore + 1, "SMOKE: merkle tree count did not increment by 1");
    }

    function _checkIsmCrypto(Env memory e, string memory keysJson) internal view {
        bytes memory syntheticCosmosMsg = abi.encodePacked(
            uint8(3),
            uint32(0),
            COSMOS_DOMAIN,
            bytes32(uint256(0x1234)),
            ETH_DOMAIN,
            address(e.bridge).addressToBytes32(),
            e.deployer.addressToBytes32(),
            uint256(42)
        );
        require(
            address(e.routingIsm.route(syntheticCosmosMsg)) == address(e.merkleIsm),
            "SMOKE: routingIsm route mismatch"
        );

        bytes32 originMerkleHook = bytes32(uint256(0xdeadbeef));
        bytes32 msgId = syntheticCosmosMsg.id();
        bytes32[32] memory zeroProof;
        bytes32 digest = CheckpointLib.digest(
            COSMOS_DOMAIN,
            originMerkleHook,
            MerkleLib.branchRoot(msgId, zeroProof, 0),
            0,
            msgId
        );

        bytes memory sig0 = _sign(vm.parseJsonUint(keysJson, ".cosmos.validators_sorted[0].privateKey"), digest);
        bytes memory sig2 = _sign(vm.parseJsonUint(keysJson, ".cosmos.validators_sorted[2].privateKey"), digest);
        bytes memory wrongSig = _sign(vm.parseJsonUint(keysJson, ".eth.validators_sorted[0].privateKey"), digest);

        bytes memory metaHeader = abi.encodePacked(
            originMerkleHook,
            uint32(0),
            msgId,
            _packProof(zeroProof),
            uint32(0)
        );

        // Positive: valid 2-of-3 quorum MUST pass
        require(
            e.merkleIsm.verify(abi.encodePacked(metaHeader, sig0, sig2), syntheticCosmosMsg),
            "SMOKE: valid 2-of-3 metadata failed verification"
        );

        // Negative 1: insufficient 1-of-3 quorum MUST revert
        (bool shortOk, ) = address(e.merkleIsm).staticcall(
            abi.encodeCall(e.merkleIsm.verify, (abi.encodePacked(metaHeader, sig0), syntheticCosmosMsg))
        );
        require(!shortOk, "SMOKE: 1-of-3 metadata unexpectedly passed");

        // Negative 2: wrong validator signer MUST revert
        (bool wrongOk, ) = address(e.merkleIsm).staticcall(
            abi.encodeCall(e.merkleIsm.verify, (abi.encodePacked(metaHeader, sig0, wrongSig), syntheticCosmosMsg))
        );
        require(!wrongOk, "SMOKE: unauthorized signer unexpectedly passed");
    }

    function _sign(uint256 pk, bytes32 digest) internal pure returns (bytes memory) {
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(pk, digest);
        return abi.encodePacked(r, s, v);
    }

    function _packProof(bytes32[32] memory proof) internal pure returns (bytes memory out) {
        out = new bytes(1024);
        for (uint256 i = 0; i < 32; i++) {
            bytes32 elem = proof[i];
            assembly {
                mstore(add(add(out, 32), mul(i, 32)), elem)
            }
        }
    }
}
