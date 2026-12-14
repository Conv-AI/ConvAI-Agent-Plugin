"""Save the selected editor's native viewport capture for visual review."""
import argparse
import base64
import json
from pathlib import Path
import struct
import subprocess
import sys


def viewport_png(content):
    for item in content:
        if item.get("type") == "image":
            image = item
        elif item.get("type") == "text":
            try:
                value = json.loads(item["text"])["returnValue"]
            except (ValueError, KeyError, TypeError):
                continue
            if not isinstance(value, dict):
                continue
            image = value.get("image", value)
        else:
            continue
        if not isinstance(image, dict) or not image.get("data"):
            continue
        data = base64.b64decode(image["data"], validate=True)
        if (len(data) < 45 or not data.startswith(b"\x89PNG\r\n\x1a\n")
                or data[12:16] != b"IHDR" or data[-8:-4] != b"IEND"):
            raise ValueError("The editor did not return a complete PNG")
        width, height = struct.unpack(">II", data[16:24])
        if not width or not height:
            raise ValueError("Empty editor viewport")
        return data, width, height
    raise ValueError("No viewport image in the editor response")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path, help="New PNG in an existing directory")
    parser.add_argument("--engine", type=Path, help="Custom Unreal installation")
    args = parser.parse_args()
    project = args.project.resolve(strict=True)
    output = args.output.resolve()
    if output.suffix.lower() != ".png" or output.exists():
        parser.error("Choose a new .png file for this capture")
    command = [sys.executable, str(Path(__file__).with_name("unreal.py")),
               "call", str(project), "call_tool"]
    if args.engine:
        command.extend(["--engine", str(args.engine)])
    request = {"toolset_name": "EditorToolset.EditorAppToolset",
               "tool_name": "CaptureViewport",
               "arguments": {"captureTransform": None, "annotations": None, "bShowUI": False}}
    response = subprocess.run(command, input=json.dumps(request), stdout=subprocess.PIPE,
                              text=True, check=True)
    data, width, height = viewport_png(json.loads(response.stdout))
    with output.open("xb") as stream:
        stream.write(data)
    print(f"{output} ({width} x {height})")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
