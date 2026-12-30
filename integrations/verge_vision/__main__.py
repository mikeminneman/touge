"""Run a private benchmark or a registered review. No packaging or game access."""

import argparse

from . import clip, experiment, feedback, studio
from .render import render


def allowed(plan, diagnostic=False):
    """A failed fit may only be studied as an explicit synthetic control."""
    flagged = any(plan["flags"].values())
    if diagnostic:
        studio.require(plan["synthetic"], "Use diagnostics only on synthetic controls")
        return True
    return not flagged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="op", required=True)
    p = sub.add_parser(
        "benchmark",
        help="Generate clean-mask and video trials in fresh private directories",
    )
    p.add_argument("name")
    p = sub.add_parser(
        "register", help="Align, segment and compare an authorized private video"
    )
    p.add_argument("manifest")
    p.add_argument("name")
    p = sub.add_parser(
        "plan", help="Propose a low-cover fraction from a registered video"
    )
    p.add_argument("name")
    p.add_argument("clip")
    p = sub.add_parser(
        "evaluate", help="Render one previously planned density in the private editor"
    )
    p.add_argument("name")
    p.add_argument("output")
    p.add_argument(
        "--diagnostic",
        action="store_true",
        help="Study a failed synthetic fit in isolation",
    )
    args = parser.parse_args()
    trial = studio.safe(args.name)
    work = studio.PRIVATE / trial
    if args.op == "register":
        clip.import_clip(args.manifest, trial)
        return
    if args.op == "plan":
        experiment.propose(trial, args.clip)
        return
    if args.op == "benchmark":
        studio.require(not work.exists(), "Use a new benchmark name")
        for suffix in ("-clean", "-single", "-reel", "-fit"):
            studio.require(
                not (studio.WEB / studio.safe(trial + suffix)).exists(),
                "Reserved result name",
            )
        render(trial, "target", 0.61)
        feedback.fixture(work)
        feedback.estimate(work)
        render(trial, "candidate", studio.read(work / "proposal.json")["fraction"])
        studio.publish(trial + "-clean", lambda out: feedback.results(work, out))
        clip.import_clip("camera.json", trial + "-single", fixture=trial)
        experiment.sequence(trial, trial + "-reel")
        experiment.propose(trial, trial + "-reel")
        output = trial + "-fit"
    else:
        output = studio.safe(args.output)
    studio.require(not (studio.WEB / output).exists(), "Preserve existing results")
    plan = studio.read(work / "video-plan.json")
    if not allowed(plan, getattr(args, "diagnostic", False)):
        print("Holding the video estimate for independent review", plan["flags"])
        return
    studio.require(
        studio.digest(studio.WEB / studio.safe(plan["clip"]) / "index.json")
        == plan["sha"],
        "Reference has changed",
    )
    render(trial, "video-candidate", plan["fraction"])
    experiment.assess(trial, "video-candidate", output)


if __name__ == "__main__":
    main()
