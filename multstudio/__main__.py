"""MultStudio command line, with no GUI dependencies in headless mode."""
import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .project import album, binary, ENGINES, FPS, Problem, read, run
from .render import captions, encoder, ff, render


def doctor(log=print):
    for name in ("ffmpeg", "ffprobe"):
        log(run([binary(name), "-version"]).splitlines()[0])
    for flag, names in [("-filters", ("xfade", "acrossfade", "loudnorm", "subtitles", "ass")),
                        ("-encoders", ("libx264", "aac"))]:
        listing = run(ff()+[flag])
        options = {s.split()[1] for s in listing.splitlines() if len(s.split()) > 1}
        for name in names:
            if name not in options:
                raise Problem(f"FFmpeg missing {name}")
    log(f"Auto encoder · {encoder('auto')}")


def batch(folder, output, device, clean, log=print):
    folder, output = Path(folder), Path(output)
    jobs = sorted(folder.glob("*.json"))
    if not jobs:
        raise Problem("No JSON projects in folder")
    failed = []
    for job in jobs:
        try:
            log(job.name)
            render(read(job), output / job.stem, device, clean, log)
        except (OSError, ValueError) as error:
            failed.append(job.name)
            log(f"{job.name} · {error}")
    if failed:
        raise Problem("Failed: " + ", ".join(failed))


def main(argv=None):
    cli = argparse.ArgumentParser(prog="multstudio")
    cli.add_argument("--version", action="version", version=__version__)
    commands = cli.add_subparsers(dest="action")
    commands.add_parser("doctor", help="check the installed tools")
    commands.add_parser("gui", help="desktop editor")
    for action in ("demo", "init", "check", "render", "batch"):
        sub = commands.add_parser(action)
        sub.add_argument("path", type=Path)
        if action in ("render", "batch"):
            sub.add_argument("-o", "--output", required=True, type=Path)
            sub.add_argument("--device", choices=ENGINES, default="cpu")
            sub.add_argument("--clean", action="store_true", help="also export without captions")
    args = cli.parse_args(argv)
    try:
        if args.action in (None, "gui"):
            from .bootstrap import start
            return start()
        elif args.action == "doctor":
            doctor()
        elif args.action == "init":
            doc = album(args.path)
            if not doc["scenes"]:
                raise Problem("Empty media folder")
            with (args.path / "project.json").open("x", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, indent=2)
        elif args.action == "demo":
            from .demo import demo
            demo(args.path)
        elif args.action == "batch":
            batch(args.path, args.output, args.device, args.clean)
        else:
            plan = read(args.path)
            if args.action == "check":
                print(json.dumps({"frames": plan.frames, "seconds": plan.frames / FPS,
                                  "outputs": plan.dimensions(), "captions": bool(captions(plan))}))
            else:
                render(plan, args.output, args.device, args.clean)
        return 0
    except (OSError, ValueError, ImportError) as error:
        print(f"MultStudio: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
