"""EchoDZPRO launcher. Inventory commands remain independent of Qt."""
import argparse
import sys
import struct
from echodzpro import __version__
from echodzpro.inventory import validate_inventory


def main(argv=None):
    parser = argparse.ArgumentParser(description=f"EchoDZPRO {__version__}")
    parser.add_argument("--version", action="version", version=f"EchoDZPRO {__version__}")
    parser.add_argument("--check", action="store_true", help="Validate inventory and traceability.")
    parser.add_argument("--reference", help="Optional original SonarDZPRO_v3_122.zip to verify.")
    parser.add_argument("--smoke-gui", action="store_true", help="Open, render and close the main Qt window automatically.")
    parser.add_argument("--check-3d", action="store_true", help="Run an isolated synthetic Qt/VTK framebuffer diagnostic.")
    parser.add_argument("--check-3d-export", action="store_true", help="Run an isolated synthetic 3D GeoTIFF export diagnostic.")
    parser.add_argument("--probe-gui", action="store_true", help="Use the original environment probe for regression.")
    parser.add_argument("--scene3d-worker", help=argparse.SUPPRESS)
    parser.add_argument("--scene3d-archive", help=argparse.SUPPRESS)
    parser.add_argument("--scene3d-archive-server", help=argparse.SUPPRESS)
    parser.add_argument("--preflight", nargs="+", metavar="FILE", help="Inspect recording candidates without decoding or Qt.")
    parser.add_argument("--index-rsd", metavar="FILE", help="Validate and index an RSD file; print channel summary as JSON.")
    parser.add_argument("--decode-rsd", metavar="FILE", help="Decode RSD metadata and summarize channels as JSON.")
    parser.add_argument("--decode-txt", metavar="FILE", help="Decode Bubbles TXT and summarize as JSON.")
    parser.add_argument("--decode-gpr", nargs=3, metavar=("TXT", "SAMPLES", "DT_NS"),
                        help="Check a ground radar TXT using explicit geometry.")
    parser.add_argument("--decode-air",nargs=3,metavar=("BIN","SAMPLES","DT_NS"),
                        help="Validate airborne Float32 channels without importing GPS.")
    parser.add_argument("--decode-air-reflex",metavar="FILE",
                        help="Validate an airborne ReflexW radar pair.")
    args = parser.parse_args(argv)
    if sys.version_info[:3] != (3, 13, 5) or struct.calcsize("P") != 8:
        parser.exit(2, "Python 3.13.5 x64 is required.\n")
    if args.check_3d_export:
        if any(value for key,value in vars(args).items() if key != 'check_3d_export'):
            parser.error('--check-3d-export cannot be combined with other commands')
        import json
        try:
            from echodzpro.scene3d.surface_export_selftest import run_selftest
            print(json.dumps(run_selftest(),ensure_ascii=True,allow_nan=False))
        except Exception as exc:
            parser.exit(1,f'3D export diagnostic failed: {exc}\n')
        return 0
    if args.check_3d:
        if any(value for key,value in vars(args).items() if key != 'check_3d'):
            parser.error('--check-3d cannot be combined with other commands')
        import json
        try:
            from echodzpro.scene3d.selftest import run_selftest
            print(json.dumps(run_selftest(),ensure_ascii=True,allow_nan=False))
        except Exception as exc:
            parser.exit(1,f'3D diagnostic failed: {exc}\n')
        return 0
    if args.scene3d_worker:
        from echodzpro.scene3d.worker import run
        return run(args.scene3d_worker)
    if args.scene3d_archive:
        from echodzpro.scene3d.archive_viewer import run_archive
        return run_archive(args.scene3d_archive,args.scene3d_archive_server)
    if args.decode_air_reflex:
        if any(v for k,v in vars(args).items() if k!="decode_air_reflex"):
            parser.error("--decode-air-reflex cannot be combined with other commands")
        import json
        import tempfile
        from echodzpro.readers.radar_reflex import read_radar, trace_geometry
        from echodzpro.readers import ReaderError
        import numpy as np
        try:
            result=read_radar(args.decode_air_reflex,cache_directory=tempfile.gettempdir())
        except (ReaderError,OSError,ValueError) as exc:
            parser.exit(1,f"ReflexW radar decode failed: {exc}\n")
        p=result.profile
        headers=np.frombuffer(result.trace_headers,dtype="u1").reshape(-1,154)
        delays=trace_geometry(headers)["delay_ns"]
        print(json.dumps(dict(source_sha256=p.source.sha256,header_sha256=p.companion_sha256,
            stream=p.source.stream,samples=p.shape[0],traces=p.shape[1],
            first_ns=float(p.sample_axes[0].values[0]),last_ns=float(p.sample_axes[0].values[-1]),
            delay_min_ns=float(delays.min()),delay_max_ns=float(delays.max())),allow_nan=False))
        return 0
    if args.decode_air:
        if any(v for k,v in vars(args).items() if k!="decode_air"):
            parser.error("--decode-air cannot be combined with other commands")
        import json, hashlib
        from echodzpro.readers.airborne import read_airborne
        from echodzpro.readers import ReaderError
        path,samples,dt=args.decode_air
        try:
            p=read_airborne(path,samples=int(samples),dt_ns=float(dt))
        except (ReaderError,OSError,ValueError) as exc:
            parser.exit(1,f"Airborne BIN decode failed: {exc}\n")
        digest=hashlib.sha256()
        for j in range(0,p.shape[1],64):
            digest.update(p.amplitudes[:,j:j+64].T.tobytes())
        print(json.dumps(dict(source_sha256=p.source.sha256,decoded_sha256=digest.hexdigest(),
            stream=p.source.stream,samples=p.shape[0],traces=p.shape[1],
            dt_ns=float(dt),last_ns=float(p.sample_axes[0].values[-1])),allow_nan=False))
        return 0
    if args.decode_gpr:
        if any((args.decode_txt,args.decode_rsd,args.index_rsd,args.preflight,args.check,
                args.reference,args.smoke_gui,args.probe_gui)):
            parser.error("--decode-gpr cannot be combined with other commands")
        import json
        from echodzpro.readers.gpr_txt import read_gpr_txt
        from echodzpro.readers import ReaderError
        path, samples, dt = args.decode_gpr
        try:
            result = read_gpr_txt(path,samples=int(samples),dt_ns=float(dt))
        except (ReaderError,OSError,ValueError) as exc:
            parser.exit(1,f"GPR TXT decode failed: {exc}\n")
        profile = result.profile
        print(json.dumps(dict(source_sha256=profile.source.sha256, samples=profile.shape[0],
                              traces=profile.shape[1], dt_ns=float(dt), joined=result.joined,
                              valid_samples=int(profile.valid_mask.sum()), partial=result.partial,
                              rejected=result.rejected, battery_lines=result.battery_lines),
                         indent=2,allow_nan=False))
        return 0
    if args.decode_txt:
        if any((args.decode_rsd,args.index_rsd,args.preflight,args.check,args.reference,args.smoke_gui,args.probe_gui)):
            parser.error("--decode-txt cannot be combined with other commands")
        import json
        from echodzpro.readers import read_bubbles_txt, ReaderError
        try:
            result=read_bubbles_txt(args.decode_txt).summary()
        except (ReaderError,OSError) as exc:
            parser.exit(1,f"Bubbles TXT decode failed: {exc}\\n")
        print(json.dumps(result,indent=2,allow_nan=False))
        return 0
    if args.decode_rsd:
        if args.index_rsd or args.preflight or args.check or args.reference or args.smoke_gui or args.probe_gui:
            parser.error("--decode-rsd cannot be combined with other commands")
        import json
        from echodzpro.readers import RSDRecording, ReaderError
        try:
            result = RSDRecording(args.decode_rsd).summary()
        except (ReaderError, OSError) as exc:
            parser.exit(1, f"RSD decode failed: {exc}\\n")
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    if args.index_rsd:
        if args.preflight or args.check or args.reference or args.smoke_gui or args.probe_gui:
            parser.error("--index-rsd cannot be combined with other commands")
        import json
        from echodzpro.readers import index_rsd, ReaderError
        try:
            result = index_rsd(args.index_rsd)
        except (ReaderError, OSError) as exc:
            parser.exit(1, f"RSD index failed: {exc}\\n")
        print(json.dumps(result.summary(), indent=2))
        return 0
    if args.preflight:
        if args.check or args.reference or args.smoke_gui or args.probe_gui:
            parser.error("--preflight cannot be combined with inventory or GUI commands")
        import json
        from dataclasses import asdict
        from echodzpro.readers import preflight_many
        results = preflight_many(args.preflight)
        print(json.dumps([asdict(r) for r in results], indent=2, ensure_ascii=True))
        return int(any(r.error is not None for r in results))
    if args.check or args.reference:
        if args.smoke_gui or args.probe_gui:
            parser.error("--smoke-gui cannot be combined with inventory commands")
        try:
            stats = validate_inventory(args.reference)
        except (ValueError, OSError) as exc:
            parser.exit(1, f"Inventory check failed: {exc}\n")
        print("Inventory OK:", stats)
        if getattr(sys, "frozen", False):
            from echodzpro.runtime_check import check_runtime
            check_runtime()
        return 0
    try:
        if args.probe_gui:
            from echodzpro.ui.probe import run
        else:
            from echodzpro.ui.main import run
    except ImportError as exc:
        parser.exit(2, f"GUI dependencies unavailable: {exc}. Run Start_EchoDZPRO.bat first.\n")
    return run(smoke=args.smoke_gui)


if __name__ == "__main__":
    raise SystemExit(main())
