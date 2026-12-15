// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title MachineHealthLedger
/// @notice Blockchain integrity layer of the Machine-Health Digital Twin.
///         Raw sensor data never goes on-chain. For each batch of readings the
///         backend anchors a commitment:
///           merkleRoot   = Merkle root over SHA-256(canonical record)
///           previousHash = batchHash of the previous batch (hash chain)
///           batchHash    = SHA-256(merkleRoot || previousHash)   <- recomputed ON-CHAIN
///           archiveSha256= SHA-256 of the exact JSON file stored on IPFS
///           ipfsCid      = content identifier of that file
contract MachineHealthLedger {
    struct Batch {
        bytes32 deviceHash;
        bytes32 merkleRoot;
        bytes32 previousHash;
        bytes32 batchHash;
        bytes32 archiveSha256;
        string ipfsCid;
        uint32 recordCount;
        uint32 firstSeq;
        uint32 lastSeq;
        uint64 anchoredAt;
        address writer;
    }

    address public immutable owner;
    uint256 public latestBatchId;
    bytes32 public lastBatchHash;

    mapping(address => bool) public authorizedWriters;
    mapping(bytes32 => bool) public registeredDevices;
    mapping(uint256 => Batch) private batches;

    event WriterAuthorizationChanged(address indexed writer, bool allowed);
    event DeviceRegistrationChanged(bytes32 indexed deviceHash, bool registered);
    event BatchAnchored(
        uint256 indexed batchId,
        bytes32 indexed batchHash,
        bytes32 indexed deviceHash,
        bytes32 merkleRoot,
        string ipfsCid,
        uint32 recordCount,
        address writer
    );

    modifier onlyOwner() {
        require(msg.sender == owner, "Not contract owner");
        _;
    }

    modifier onlyWriter() {
        require(authorizedWriters[msg.sender], "Not authorized writer");
        _;
    }

    constructor() {
        owner = msg.sender;
    }

    // ------------------------------------------------------------ admin
    function setAuthorizedWriter(address writer, bool allowed) external onlyOwner {
        require(writer != address(0), "Invalid writer");
        authorizedWriters[writer] = allowed;
        emit WriterAuthorizationChanged(writer, allowed);
    }

    function registerDevice(bytes32 deviceHash, bool allowed) external onlyOwner {
        require(deviceHash != bytes32(0), "Invalid device hash");
        registeredDevices[deviceHash] = allowed;
        emit DeviceRegistrationChanged(deviceHash, allowed);
    }

    // ------------------------------------------------------------ anchoring
    function anchorBatch(
        uint256 batchId,
        bytes32 deviceHash,
        bytes32 merkleRoot,
        bytes32 previousHash,
        bytes32 batchHash,
        bytes32 archiveSha256,
        string calldata ipfsCid,
        uint32 recordCount,
        uint32 firstSeq,
        uint32 lastSeq
    ) external onlyWriter {
        require(batchId == latestBatchId + 1, "Invalid batch sequence");
        require(registeredDevices[deviceHash], "Device not registered");
        require(previousHash == lastBatchHash, "Previous hash mismatch");
        require(merkleRoot != bytes32(0) && archiveSha256 != bytes32(0), "Empty hash");
        require(batchHash == sha256(abi.encodePacked(merkleRoot, previousHash)), "Batch hash mismatch");
        require(bytes(ipfsCid).length > 0, "Missing IPFS CID");
        require(recordCount > 0, "Empty batch");

        batches[batchId] = Batch({
            deviceHash: deviceHash,
            merkleRoot: merkleRoot,
            previousHash: previousHash,
            batchHash: batchHash,
            archiveSha256: archiveSha256,
            ipfsCid: ipfsCid,
            recordCount: recordCount,
            firstSeq: firstSeq,
            lastSeq: lastSeq,
            anchoredAt: uint64(block.timestamp),
            writer: msg.sender
        });
        latestBatchId = batchId;
        lastBatchHash = batchHash;
        emit BatchAnchored(batchId, batchHash, deviceHash, merkleRoot, ipfsCid, recordCount, msg.sender);
    }

    // ------------------------------------------------------------ queries
    function getBatch(uint256 batchId) external view returns (Batch memory) {
        require(batchId > 0 && batchId <= latestBatchId, "Batch not found");
        return batches[batchId];
    }

    function isBatchAnchored(uint256 batchId, bytes32 batchHash) external view returns (bool) {
        return batchId > 0 && batchId <= latestBatchId && batches[batchId].batchHash == batchHash;
    }

    /// @notice Proves on-chain that ONE record (leaf = SHA-256 of its canonical JSON)
    ///         belongs to an anchored batch. Pairs are hashed in sorted order.
    function verifyRecord(uint256 batchId, bytes32 leaf, bytes32[] calldata proof) external view returns (bool) {
        if (batchId == 0 || batchId > latestBatchId) return false;
        bytes32 h = leaf;
        for (uint256 i = 0; i < proof.length; i++) {
            bytes32 p = proof[i];
            h = h < p ? sha256(abi.encodePacked(h, p)) : sha256(abi.encodePacked(p, h));
        }
        return h == batches[batchId].merkleRoot;
    }
}
