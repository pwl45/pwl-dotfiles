"""Ask a running Clef server (see serve.py) to decide questions about a state.

The state is the positional argument, or stdin when it is omitted. Questions are a
JSON object mapping question IDs to questions, given inline or as ``@file.json``.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request


def load_questions(arg: str) -> dict:
    """Parse questions from inline JSON or from ``@path``."""
    if arg.startswith("@"):
        with open(arg[1:]) as file:
            return json.load(file)
    return json.loads(arg)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("state", nargs="?", help="state to decide on (default: read stdin)")
    parser.add_argument("-q", "--questions", required=True, help="questions as JSON or @file.json")
    parser.add_argument("--url", default="http://127.0.0.1:8090/v1/systemone")
    args = parser.parse_args()

    state = args.state if args.state is not None else sys.stdin.read()
    body = json.dumps({"state": state, "questions": load_questions(args.questions)}).encode()
    request = urllib.request.Request(args.url, body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request) as response:
            print(json.dumps(json.load(response), indent=2))
    except urllib.error.HTTPError as error:
        sys.exit(f"clef-ask: {error.code}: {json.load(error).get('error')}")
    except urllib.error.URLError as error:
        sys.exit(f"clef-ask: cannot reach {args.url} ({error.reason}); is serve.py running?")


if __name__ == "__main__":
    main()
