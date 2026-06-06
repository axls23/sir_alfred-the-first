# Local Storage Steward

## Product Document

**Status:** Draft
**Scope:** Local-only storage intelligence for consumer Windows devices
**Goal:** Help users reclaim disk space without manually hunting through caches, logs, installers, and stale app data

## Technical Executive Plan

### Purpose

Build a trustworthy Windows-native storage assistant that finds reclaimable space locally, explains risk clearly, and cleans only with reversible safeguards.

### Strategy

- Start with rules and metadata, not heavy AI.
- Treat Windows integration as a first-class product surface, not an implementation detail.
- Make quarantine and restore the default safety mechanism.
- Add local AI only where it improves ranking, explanation, or classification confidence.

### Delivery Phases

1. Discovery and architecture
  - Confirm Windows service, tray app, and notification model.
  - Define protected locations, cleanup thresholds, and audit requirements.
  - Choose the local data model for file inventory and policies.

2. MVP foundation
  - Build the inventory scanner and local store.
  - Implement basic cleanup rules for temp, cache, and stale artifacts.
  - Add quarantine, restore, and audit logging.

3. Windows integration
  - Wire up background execution, tray controls, and toast notifications.
  - Support known folders and NTFS-aware handling.
  - Validate behavior with locked files, long paths, and permission boundaries.

4. Local intelligence
  - Add lightweight classification using metadata and path signals.
  - Rank cleanup candidates by size, confidence, and user impact.
  - Keep explanations short, human-readable, and local-only.

5. Hardening and expansion
  - Tune false-positive rates and restore behavior.
  - Add device profiles and smarter user preference learning.
  - Extend to package managers, duplicate detection, and disk-pressure prediction.

### Executive Success Criteria

- Users can safely recover meaningful space without manual hunting.
- Cleanup actions are reversible by default.
- Local analysis remains private and offline.
- The system produces few false positives and clear explanations.
- Windows integration feels native and low friction.

### Key Risks

- Over-cleaning user-owned data.
- Windows edge cases around permissions, locks, and path handling.
- Model complexity growing faster than product value.
- Background scanning becoming noisy or expensive.

### Decision Rule

If a feature does not improve safety, clarity, or reclaimable space, defer it until after the MVP is stable.

## 1. Problem

Consumer devices accumulate bloat quickly: package caches, browser caches, temporary files, update leftovers, logs, duplicate downloads, model weights, and old installers. On a normal PC, this data is spread across many directories and apps, and the user usually has no reliable way to know what is safe to remove.

Manual cleanup is slow, risky, and repetitive. Users either ignore the problem until the machine is nearly full or delete data blindly and later discover something important was removed.

## 2. Product Vision

Local Storage Steward is a local background assistant that continuously observes storage growth, identifies likely bloat, and notifies the user when a meaningful amount of reclaimable space is available. It keeps the whole process on-device so the user's files and usage patterns stay private.

The product should feel like a trusted storage operator, not a file shredder:

- It watches quietly in the background.
- It explains what it found in plain language.
- It asks before taking risky actions.
- It always keeps a rollback path.

## 3. Goals

- Reclaim disk space with minimal user effort.
- Reduce the stress of manual cleanup.
- Keep all analysis local to the device.
- Preserve important files by default.
- Make cleanup reversible wherever possible.
- Adapt to each user's habits over time.

## 4. Non-Goals

- Cloud-based scanning or telemetry.
- Silent deletion of user-authored content.
- Cross-device account sync.
- Antivirus, malware removal, or general system repair.
- Full replacement for Windows Storage settings.

## 5. Target Users

- Power users who install many tools and caches.
- Developers whose machines fill up with package stores and model artifacts.
- Everyday users who want a simple "free up space" experience without manual cleanup.
- IT-managed consumer fleets where local privacy is still required.

## 6. Core Experience

### 6.1 Background Monitoring

The product runs as a Windows background service or scheduled task. It tracks growth in known bloat locations such as:

- Temp folders
- Browser caches
- Package managers
- Installer caches
- Crash logs
- Model caches
- Download folders
- Duplicate media or archives

### 6.2 Notification Flow

When reclaimable storage crosses a threshold, the system notifies the user:

- "We found 12.4 GB of safe cleanup candidates."
- "This cache has not been used in 45 days."
- "This folder is large and probably disposable, but it is user-owned."

### 6.3 User Actions

The notification or tray UI offers a small set of actions:

- Clean now
- Review details
- Defer
- Always ignore this source
- Protect this folder

### 6.4 Reversible Cleanup

Any risky cleanup should use a quarantine stage first. The file is moved to a local holding area, and the user can restore it during a retention window before permanent deletion.

## 7. Product Principles

- Local-first: all classification and decisions happen on the device.
- Explainable: every recommendation should be human-readable.
- Reversible: default to quarantine over permanent delete.
- Conservative: never assume user data is safe to remove.
- Adaptive: learn which paths the user repeatedly opens or restores.
- Low friction: ask only when the cleanup is meaningful.

## 8. System Architecture

```mermaid
flowchart LR
  A[File system events] --> B[Scanner]
  B --> C[Local inventory]
  C --> D[Semantic classifier]
  D --> E[Policy engine]
  E --> F[Recommendation engine]
  F --> G[Tray UI / toast]
  G --> H[User approval]
  H --> I[Quarantine or cleanup]
  I --> J[Audit log / restore]
```

### 8.1 Components

- Scanner: watches file system changes and performs periodic rescans.
- Inventory store: records files, folders, size, age, origin, and access signals.
- Semantic classifier: labels items as cache, installer, source, media, archive, model weight, or protected content.
- Policy engine: applies user preferences and safety rules.
- Recommendation engine: ranks cleanup opportunities by size, risk, and confidence.
- UI layer: tray app and notifications for review and approval.
- Quarantine store: temporary local holding area for reversible cleanup.
- Audit log: records what was recommended, approved, cleaned, and restored.

## 9. Data Representation

The product should not rely on a single flat file list. It needs a layered representation:

### 9.1 Record Layer

One record per file, folder, cache root, or app artifact.

Fields:

- Stable ID
- Path
- Size
- Creation time
- Modified time
- Last accessed time
- Owner app or process
- File type
- Hash or fingerprint when needed

### 9.2 Semantic Layer

Derived labels describing what the item likely means:

- cache
- temp
- installer
- log
- duplicate
- model-weight
- project
- archive
- media
- protected

### 9.3 Relationship Layer

Links between items and concepts:

- belongs-to project
- created-by app
- duplicate-of another file
- derived-from source folder
- child-of parent directory
- controlled-by policy rule

### 9.4 Policy Layer

User-specific rules and system defaults:

- Never delete Documents
- Auto-clean temp older than N days
- Quarantine large caches before deletion
- Ask before touching anything over 1 GB
- Protect folders pinned by the user

### 9.5 Action Layer

The final state of an item:

- recommended
- ignored
- quarantined
- cleaned
- compressed
- archived
- restored

## 10. Local Privacy Model

All analysis should remain on the device.

Recommended constraints:

- No file contents leave the machine.
- No cloud inference is required.
- No external account is needed for core functionality.
- Sensitive paths can be excluded by default.
- The user can inspect and export the local audit log.

If deeper classification is used, it should rely on metadata, filenames, folder structure, and lightweight local summaries first.

## 11. Windows Integration

The product should integrate with Windows, not fight it.

Recommended approach:

- Background service or scheduled task for continuous scanning.
- Tray application for user-facing control.
- Toast notifications or Action Center prompts.
- NTFS-aware scanning where available.
- Known-folder support for Documents, Downloads, Desktop, and AppData.
- Recycle Bin or quarantine directory for recovery.

## 12. Safety Model

Cleanup must be staged by risk:

### Tier 1: Safe Auto-Cleanup

Examples:

- temp files older than the threshold
- stale package caches
- crashed app logs
- orphaned installer artifacts

### Tier 2: User Confirmation

Examples:

- large download folders
- duplicate media
- old archives
- app caches with uncertain ownership

### Tier 3: Protected or Sensitive

Examples:

- user documents
- active project folders
- source trees
- financial records
- research data

## 13. User Journeys

### 13.1 Passive Cleanup

1. The agent observes that 18 GB of stale caches accumulated.
2. It sends a notification with a short explanation.
3. The user taps Clean now.
4. The system quarantines the files.
5. After the retention window, the files are permanently deleted.

### 13.2 Review First

1. The agent finds a large folder but confidence is low.
2. It prompts the user to review details.
3. The user marks the folder as important or disposable.
4. The policy engine learns the preference.

### 13.3 Protected Folder

1. The agent sees a recurring folder the user opens often.
2. It marks the folder as protected.
3. Future scans ignore it unless the user changes the rule.

## 14. Success Metrics

- Disk space reclaimed per device per month.
- Percentage of recommendations accepted.
- Restore rate after cleanup.
- Number of false-positive cleanup suggestions.
- Time from notification to user action.
- Reduction in low-disk-space events.

## 15. MVP Scope

The first version should do only a few things well:

- Track large caches and temp locations.
- Classify obvious bloat locally.
- Notify the user when reclaimable space is meaningful.
- Quarantine before delete.
- Keep an audit trail and restore path.
- Offer basic allowlist and denylist rules.

## 16. Future Extensions

- Duplicate detection across media and project folders.
- Smarter semantic memory about user workspaces.
- Integration with package managers for safe cache cleanup.
- Disk pressure prediction before the drive is full.
- Device profiles for developers, creators, and general users.

## 17. Open Questions

- What threshold should trigger a notification by default?
- Which folders should be protected on first run?
- How long should quarantine retention last?
- Should the system support multiple cleanup modes: conservative, balanced, aggressive?
- Which signals are enough for confident classification without reading content?

## 18. Complexity Math

If we split the problem into platform work, safety work, and local AI work, the product is medium-high complexity rather than simple utility software.

### 18.1 Rough Complexity Score

Use a 0 to 5 scale for each area:

- Windows integration: 4
- Storage inventory and scanning: 4
- Safety and rollback: 5
- Local AI classification: 4
- UX and explanation layer: 3

Total: 20 / 25

That means the hard part is not the cleanup action itself. The hard part is making the system trustworthy, low-friction, and reversible on Windows.

### 18.2 Where the Cost Comes From

- Windows service, scheduled task, tray app, and toast integration add platform friction.
- NTFS scanning, known-folder handling, and file locking make inventory logic more complex than a normal desktop app.
- Quarantine, restore, and audit logging add state management and edge cases.
- Local AI adds model packaging, inference latency, update strategy, and offline fallback behavior.

### 18.3 Relative Effort Estimate

If the MVP is rules-first and uses only metadata heuristics, the local AI portion can stay out of the critical path.

- Rules-first MVP: 1.0x baseline
- Add Windows-native service and tray UX: +0.8x
- Add quarantine and restore guarantees: +0.6x
- Add local AI classifier: +0.7x to +1.2x depending on model size and explainability

So a practical build order is:

1. Rules-only cleanup engine
2. Windows integration and audit trail
3. Quarantine and restore
4. Lightweight local AI classification
5. Smarter ranking and personalization

### 18.4 Bottom Line

The integration with Windows and local AI models is not a linear add-on. Each one multiplies the trust and testing burden. The safest assumption is that AI improves recommendation quality later, but Windows integration determines whether the product feels solid at all.
