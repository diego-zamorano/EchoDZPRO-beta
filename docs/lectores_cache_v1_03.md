# v1.03 — Reader infrastructure and cache

## Scope

Preflight and bounded raw storage for RSD, Bubbles TXT/DAT, SEG-Y. This is not a production acquisition decoder. `Profile` from v1.02 remains an immutable in-memory snapshot; the later readers will connect decoded blocks and their source record IDs to the scientific domain. There is no new Qt tool in this milestone. GPR/Airborne Radar are outside scope; no radar reader or dependency is introduced.

## Format registry

`default_registry().detect(ByteSource(path))` reads up to 3600 bytes and returns a `Candidate` or raises a diagnostic. `Candidate` is not proof of validity. `needs_metadata` indicates that essential acquisition metadata or domain confirmation is required before decoding, not that other candidates have complete metadata.

| Candidate | Evidence | Not validated |
|---|---|---|
| Garmin RSD | Little-endian magic 7C 4B 26 D9 in first 1024 bytes, file longer than 20480-byte header | Field structure, record lengths, footer, channels and data |
| Bubbles TXT | Finite positive SAMPLERATE on first line and body present | Trace content, hex Float32, GPS/time, dimensions |
| Bubbles DAT | Exact 158-byte header of the known variant and whole record count | Each trace header and payload; sample rate and auxiliary CSV |
| SEG-Y | One plausible endian layout, rev 0/1, known ext. text count, formats 1/2/3/5, integral trace count | Trace header consistency, time semantics, GPS/CRS and domain of external files |

Reference: `detectSonarImportType.m`, `indexRSD.m`, `readBubblesDAT230.m`, `readSegy230.m`, `segyLayout230.m`, `segyDomain375.m`. Compared source text, not executed MATLAB. The Python probe is stricter than extension-only MATLAB dispatch. Explicit radar markers/extensions, unknown and conflicting formats are rejected. Unknown SEG-Y domain requires confirmation; detecting a container cannot establish its scientific domain. Raw BIN and standalone CSV are not inferred. Unsupported variants may be rejected even if a different program supports them.

`FormatRegistry.register(probe)` allows later decoder modules to register a preflight function accepting `(ByteSource, prefix_bytes)` and returning `Candidate` or `None`. Multiple matches or conflicting evidence fail closed. `preflight_many` returns an immutable tuple of per-file results (including errors) only after completion; cancellation raises `Cancelled` and returns no partial batch. No project state is changed. Progress uses integer `(done,total)`; callbacks run synchronously in caller thread. No worker/UI integration yet.

```sh
python EchoDZPRO.py --preflight recording.RSD profile.dat profile.sgy
```

JSON output in English. Exit 0 when all paths yield candidates, 1 if any preflight error, 2 on invalid CLI invocation. Does not create a profile or write to source.

## Bounded access and cache

```python
from echodzpro.readers import ByteSource, Limits, SourceCache, FlatArraySource
from echodzpro.domain import SourceIdentity

limits = Limits(block_bytes=4*1024**2, cache_bytes=8*1024**3,
                reserve_bytes=256*1024**2)
source = ByteSource('recording.RSD', limits)
# Hash incrementally, or make an optional byte-identical snapshot.
identity = SourceIdentity(source.sha256(), 'explicit-stream-id')
cache = SourceCache('local_cache', limits)
snapshot = cache.store(source)
assert snapshot.sha256() == identity.sha256
# Decoder must explicitly establish offsets, shape, dtype, byte order and layout.
# FlatArraySource is for a contiguous raw payload, not an RSD/DAT/SEG-Y decoder.
```

`ByteSource.read(offset,count,mapped=True)` maps only an aligned byte window with read-only OS `mmap`, copies requested bytes and closes mapping/handle before returning. Normal read is unbuffered. No mutable mapping escapes. `blocks()` streams sequential bytes using one descriptor; when abandoning iteration early use `with contextlib.closing(source.blocks()) as blocks:` to guarantee prompt close. `FlatArraySource` verifies declared contiguous payload size (including optional offset), numeric dtype and explicit C/F layout. `read(start,count)` and `blocks()` yield immutable NumPy arrays in storage order, without converting endian. Caller may reshape or assemble only when memory permits. The mapping primitive is Python stdlib `mmap` rather than `numpy.memmap` to guarantee deterministic closure without private NumPy APIs.

`Limits` defaults to 4 MiB per returned block, 8 GiB of logical cache file bytes and 256 MiB free-disk reserve. These are configurable library parameters, not GUI settings. Per-block limit is NOT a process-wide RAM cap: downstream retention of blocks, metadata, Python/NumPy overhead, page cache and the current in-memory `Profile` can add memory. Mapping alignment adds a bounded extra page range. System disk reserve is a preflight check, not an exclusive allocation; writes can still fail. All acquisition files are opened read-only.

`SourceCache` uses a dedicated local directory, hashes source in bounded chunks, checks quota and free space, copies to an exclusive temporary file while hashing again, fsyncs and publishes by atomic same-directory replacement. Existing SHA-256 entries are verified before reuse. Duplicate content consumes no new cache allocation; reducing quota does not evict existing entries. A new write cannot exceed quota. A cooperative exclusive writer lock prevents simultaneous writers; no eviction, index database, compression or automatic crash recovery yet. If the process dies abruptly, a stale lock or `.part` can remain. Confirm no writer is active before manually removing the stale lock/partial file. Use a trusted dedicated directory, not a shared untrusted path, and never modify a source while it is open. Stat checks detect ordinary modifications; they cannot guarantee safety against concurrent truncation of a mapped file (OS-level fault possible) or adversarial modifications. Disk failures propagate; caught failures and cooperative cancellation remove unpublished temporary files. Already published content remains valid. Atomic publication is not a guarantee of durability across sudden power loss.

Cancellation is cooperative, checked between blocks and after callbacks; an OS I/O call or fsync may not be interruptible. The final check immediately before rename is the commit boundary. No partial project state is created. No auto-resume or GPU acceleration.

## Testing and next stages

Fixtures are synthetic byte layouts, not true acquisitions. Validation of RSD index/records begins v1.10, Bubbles TXT v1.20, DAT+CSV v1.21, SEG-Y v1.22; full integration with large scientific arrays and processing outside RAM is v1.42. Multiple Picking model v1.04 will build on stable source/record keys, not displayed indexes. C01/C02 parity stays pending until full required features are integrated and tested. Qt v1.01 remains open.
