# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/) (0.x while ROInt is a research prototype on testnet).
Each release is an annotated tag `vX.Y.Z` with a GitHub Release built from its section below.

## [Unreleased]

## [0.1.0] - first public release

### Added

- `roint.Client` for the ROInt Open API: network, nodes, readings, uploads with Merkle proofs, commitments, datasets, sample sessions, events, rewards, and AI modules.
- Paging, `429` retries after `Retry-After`, and `RointError` for API errors.
- Proof and dataset verification with the standard library only.
- Optional extras: `roint[pandas]` (DataFrames and Parquet) and `roint[rewards]` (rebuild tROINT reward roots).
