# CNC drawing revision check

A program may still reference revision A09 after drawing control releases A10. This offline check reads explicit program header tags and a local release register. It produces a hold list that identifies superseded, withdrawn, unregistered and unreadable programs alongside those whose metadata matches the register.

## Reproduce the fixture

```sh
python revision.py synthetic/register.csv synthetic/current.nc synthetic/stale.nc synthetic/withdrawn.nc
python -m unittest -v
```

The command emits JSON and returns exit 1. The stale bracket program references A09 and the expected release is A10. The clamp drawing is withdrawn, so its program is also held. A hold for one program does not prevent the rest of the batch from being inspected. A corrupt or ambiguous release register stops the whole audit with exit 2. SHA-256 values identify the exact local inputs used in the audit.

## Configure the input contract

Use Python 3.10 or later. Keep the register header `part,drawing,revision,status` and use `released`, `superseded` or `withdrawn`. Each part can have at most one current released record. Revision tokens are opaque identifiers. The audit does not infer which revision is newer from its spelling.

Place one standalone `(PART=…)`, `(DRAWING=…)` and `(REV=…)` comment in the program prologue, before executable instructions and within 40 lines. Tags repeated or malformed in that scope put the file on hold. The sample program bodies only terminate. This check handles the explicit fixture convention, not all controller dialects.

Treat a match as evidence about drawing metadata only. Safe machining and release authority require their own review. The tool makes no machine calls and does not verify toolpaths or controller settings. The example is synthetic and was developed with AI assistance.
