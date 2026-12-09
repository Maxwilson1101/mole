// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity >=0.8.0;

import {Script, console2} from "forge-std/Script.sol";
import {Mailbox} from "hyperlane/Mailbox.sol";
import {MerkleTreeHook} from "hyperlane/hooks/MerkleTreeHook.sol";
import {ProtocolFee} from "hyperlane/hooks/ProtocolFee.sol";
import {ValidatorAnnounce} from "hyperlane/isms/multisig/ValidatorAnnounce.sol";
import {StaticMerkleRootMultisigIsmFactory, StaticMessageIdMultisigIsmFactory} from "hyperlane/isms/multisig/StaticMultisigIsm.sol";
import {StaticAggregationIsmFactory} from "hyperlane/isms/aggregation/StaticAggregationIsmFactory.sol";
import {DomainRoutingIsmFactory} from "hyperlane/isms/routing/DomainRoutingIsmFactory.sol";
import {DomainRoutingIsm} from "hyperlane/isms/routing/DomainRoutingIsm.sol";
import {IInterchainSecurityModule} from "hyperlane/interfaces/IInterchainSecurityModule.sol";
import {ProxyAdmin} from "hyperlane/upgrade/ProxyAdmin.sol";
import {TransparentUpgradeableProxy} from "hyperlane/upgrade/TransparentUpgradeableProxy.sol";
import {TestRecipient} from "hyperlane/test/TestRecipient.sol";
import {TestWarpBridge} from "../src/TestWarpBridge.sol";

contract DeployHyperlane is Script {
    uint32 internal constant ETH_DOMAIN = 991111;
    uint32 internal constant COSMOS_DOMAIN = 133717;
    uint8 internal constant QUORUM_THRESHOLD = 2;

    struct Deployed {
        uint256 deployBlock;
        address deployer;
        address proxyAdmin;
        address mailboxImpl;
        address mailbox;
        address merkleTreeHook;
        address protocolFee;
        address validatorAnnounce;
        address merkleIsmFactory;
        address messageIdIsmFactory;
        address aggregationIsmFactory;
        address routingIsmFactory;
        address merkleRootMultisigIsm;
        address messageIdMultisigIsm;
        address aggregationIsm;
        address domainRoutingIsm;
        address testRecipient;
        address testWarpBridge;
    }

    function run() external {
        string memory keysJson = vm.readFile("../../scripts/testbed_keys.json");
        uint256 deployerPk = vm.parseJsonUint(keysJson, ".eth.deployer.privateKey");

        // Validators signing checkpoints originating on Cosmos (sorted ascending)
        address[] memory cosmosValidators = new address[](3);
        cosmosValidators[0] = vm.parseJsonAddress(keysJson, ".cosmos.validators_sorted[0].address");
        cosmosValidators[1] = vm.parseJsonAddress(keysJson, ".cosmos.validators_sorted[1].address");
        cosmosValidators[2] = vm.parseJsonAddress(keysJson, ".cosmos.validators_sorted[2].address");

        Deployed memory d;
        d.deployer = vm.addr(deployerPk);

        vm.startBroadcast(deployerPk);

        d.deployBlock = block.number;

        // 1. Proxy infrastructure and Mailbox
        d.proxyAdmin = address(new ProxyAdmin());
        d.mailboxImpl = address(new Mailbox(ETH_DOMAIN));
        d.mailbox = address(
            new TransparentUpgradeableProxy(d.mailboxImpl, d.proxyAdmin, "")
        );

        // 2. Post-dispatch hooks and ValidatorAnnounce
        d.merkleTreeHook = address(new MerkleTreeHook(d.mailbox));
        d.protocolFee = address(new ProtocolFee(1 ether, 0, d.deployer, d.deployer));
        d.validatorAnnounce = address(new ValidatorAnnounce(d.mailbox));

        // 3. ISM Factories
        d.merkleIsmFactory = address(new StaticMerkleRootMultisigIsmFactory());
        d.messageIdIsmFactory = address(new StaticMessageIdMultisigIsmFactory());
        d.aggregationIsmFactory = address(new StaticAggregationIsmFactory());
        d.routingIsmFactory = address(new DomainRoutingIsmFactory());

        // 4. Concrete 2-of-3 Multisig, Aggregation, and DomainRouting ISMs
        d.merkleRootMultisigIsm = StaticMerkleRootMultisigIsmFactory(d.merkleIsmFactory).deploy(
            cosmosValidators,
            QUORUM_THRESHOLD
        );
        d.messageIdMultisigIsm = StaticMessageIdMultisigIsmFactory(d.messageIdIsmFactory).deploy(
            cosmosValidators,
            QUORUM_THRESHOLD
        );

        address[] memory aggModules = new address[](2);
        aggModules[0] = d.merkleRootMultisigIsm;
        aggModules[1] = d.messageIdMultisigIsm;
        d.aggregationIsm = StaticAggregationIsmFactory(d.aggregationIsmFactory).deploy(
            aggModules,
            1
        );

        uint32[] memory routeDomains = new uint32[](1);
        routeDomains[0] = COSMOS_DOMAIN;
        IInterchainSecurityModule[] memory routeModules = new IInterchainSecurityModule[](1);
        routeModules[0] = IInterchainSecurityModule(d.merkleRootMultisigIsm);
        d.domainRoutingIsm = address(
            DomainRoutingIsmFactory(d.routingIsmFactory).deploy(
                d.deployer,
                routeDomains,
                routeModules
            )
        );

        // 5. Initialize Mailbox:
        //    defaultIsm = domainRoutingIsm (routes Cosmos domain -> 2-of-3 MerkleRootMultisigIsm)
        //    defaultHook = protocolFee (0 fee)
        //    requiredHook = merkleTreeHook (every dispatch inserted once into Merkle tree)
        Mailbox(d.mailbox).initialize(
            d.deployer,
            d.domainRoutingIsm,
            d.protocolFee,
            d.merkleTreeHook
        );

        // 6. Test recipients / Warp bridge endpoint
        d.testRecipient = address(new TestRecipient());
        d.testWarpBridge = address(new TestWarpBridge(d.mailbox));

        vm.stopBroadcast();

        _writeAddresses(d);
    }

    function _writeAddresses(Deployed memory d) internal {
        string memory root = "eth";
        vm.serializeUint(root, "domainId", ETH_DOMAIN);
        vm.serializeUint(root, "chainId", block.chainid);
        vm.serializeUint(root, "deployBlock", d.deployBlock);
        vm.serializeAddress(root, "deployer", d.deployer);
        vm.serializeAddress(root, "proxyAdmin", d.proxyAdmin);
        vm.serializeAddress(root, "mailboxImpl", d.mailboxImpl);
        vm.serializeAddress(root, "mailbox", d.mailbox);
        vm.serializeAddress(root, "merkleTreeHook", d.merkleTreeHook);
        vm.serializeAddress(root, "protocolFee", d.protocolFee);
        vm.serializeAddress(root, "validatorAnnounce", d.validatorAnnounce);
        vm.serializeAddress(root, "staticMerkleRootMultisigIsmFactory", d.merkleIsmFactory);
        vm.serializeAddress(root, "staticMessageIdMultisigIsmFactory", d.messageIdIsmFactory);
        vm.serializeAddress(root, "staticAggregationIsmFactory", d.aggregationIsmFactory);
        vm.serializeAddress(root, "domainRoutingIsmFactory", d.routingIsmFactory);
        vm.serializeAddress(root, "merkleRootMultisigIsm", d.merkleRootMultisigIsm);
        vm.serializeAddress(root, "messageIdMultisigIsm", d.messageIdMultisigIsm);
        vm.serializeAddress(root, "staticAggregationIsm", d.aggregationIsm);
        vm.serializeAddress(root, "domainRoutingIsm", d.domainRoutingIsm);
        vm.serializeAddress(root, "testRecipient", d.testRecipient);
        string memory finalJson = vm.serializeAddress(root, "testWarpBridge", d.testWarpBridge);

        vm.writeJson(finalJson, "../../runtime/addresses/eth.json");
        console2.log("[OK] Deployed Hyperlane core contracts on eth-pos.");
        console2.log("     Mailbox:", d.mailbox);
        console2.log("     MerkleTreeHook:", d.merkleTreeHook);
        console2.log("     ValidatorAnnounce:", d.validatorAnnounce);
        console2.log("     DomainRoutingIsm:", d.domainRoutingIsm);
        console2.log("     MerkleRootMultisigIsm:", d.merkleRootMultisigIsm);
        console2.log("     TestWarpBridge:", d.testWarpBridge);
    }
}
