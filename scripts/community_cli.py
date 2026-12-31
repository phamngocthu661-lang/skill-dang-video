"""Vietnamese chat entry point. Browser actions require explicit opt-in."""

import argparse, json, sys
import store as st
import channel_agent as agents
import post_queue as posts
import community_worker as worker
import community_comments as comments


def parser():
    p = argparse.ArgumentParser(allow_abbrev=False)
    sub = p.add_subparsers(
        dest="cmd",
        required=True,
        parser_class=lambda **kw: argparse.ArgumentParser(allow_abbrev=False, **kw),
    )
    agents.setup(sub)
    posts.setup(sub)
    comments.setup(sub)
    sub.add_parser("pause")
    sub.add_parser("resume")
    return p


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = parser().parse_args()
    try:
        if a.cmd in ("pause", "resume"):
            result = worker.control(a.cmd == "pause")
        elif a.cmd == "comments-log":
            result = comments.dispatch(a)
        elif a.cmd == "posts-status":
            result = posts.dispatch(a)
        else:
            with st.lock("community_edit", 3):
                if a.cmd.startswith("comments-"):
                    result = comments.dispatch(a)
                elif a.cmd.startswith("posts-"):
                    result = posts.dispatch(a)
                else:
                    result = agents.dispatch(a)
        print(json.dumps(dict(ok=True, result=result), ensure_ascii=False))
    except Exception as e:
        print(json.dumps(dict(ok=False, error=str(e)[:600]), ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
