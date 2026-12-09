// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity >=0.8.0;

import {IMailbox} from "hyperlane/interfaces/IMailbox.sol";
import {IMessageRecipient} from "hyperlane/interfaces/IMessageRecipient.sol";
import {IInterchainSecurityModule, ISpecifiesInterchainSecurityModule} from "hyperlane/interfaces/IInterchainSecurityModule.sol";
import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";

/// @title TestWarpBridge
/// @notice Minimal Warp-compatible sender and recipient on eth-pos for Cosmos x/warp interop.
contract TestWarpBridge is
    Ownable,
    IMessageRecipient,
    ISpecifiesInterchainSecurityModule
{
    IMailbox public immutable mailbox;
    IInterchainSecurityModule public interchainSecurityModule;

    uint256 public receiveCount;
    uint32 public lastOrigin;
    bytes32 public lastSender;
    bytes public lastBody;

    event DispatchedToCosmos(
        bytes32 indexed messageId,
        uint32 indexed destinationDomain,
        bytes32 indexed cosmosTokenId,
        bytes32 cosmosRecipient,
        uint256 amount
    );

    event ReceivedFromCosmos(
        uint32 indexed origin,
        bytes32 indexed sender,
        bytes body,
        uint256 receiveCount
    );

    constructor(address _mailbox) {
        mailbox = IMailbox(_mailbox);
    }

    function setInterchainSecurityModule(address _ism) external onlyOwner {
        interchainSecurityModule = IInterchainSecurityModule(_ism);
    }

    /// @notice Dispatches a WarpPayload (bytes32 recipient || uint256 amount) to Cosmos x/warp.
    function sendToCosmos(
        uint32 destinationDomain,
        bytes32 cosmosTokenId,
        bytes32 cosmosRecipient,
        uint256 amount
    ) external payable returns (bytes32 messageId) {
        bytes memory warpBody = abi.encodePacked(cosmosRecipient, amount);
        messageId = mailbox.dispatch{value: msg.value}(
            destinationDomain,
            cosmosTokenId,
            warpBody
        );
        emit DispatchedToCosmos(
            messageId,
            destinationDomain,
            cosmosTokenId,
            cosmosRecipient,
            amount
        );
    }

    /// @inheritdoc IMessageRecipient
    function handle(
        uint32 _origin,
        bytes32 _sender,
        bytes calldata _body
    ) external payable override {
        require(msg.sender == address(mailbox), "TestWarpBridge: only mailbox");
        lastOrigin = _origin;
        lastSender = _sender;
        lastBody = _body;
        receiveCount += 1;
        emit ReceivedFromCosmos(_origin, _sender, _body, receiveCount);
    }
}
