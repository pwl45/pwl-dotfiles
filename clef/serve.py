"""Serve Cloudflare's Clef decision models on a single consumer GPU.

Loads Clef or Clef-Flash with bitsandbytes quantization and answers Jev/SystemOne
``POST /v1/systemone`` requests. The request and response formats are in the model card:
https://huggingface.co/Cloudflare/clef. Images are sent as base64 strings or data URIs.
"""

import argparse
import base64
import io
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

import torch
from huggingface_hub import snapshot_download
from PIL import Image
from transformers import BitsAndBytesConfig

# Model name -> (Hugging Face repo, default quantization that fits in 16 GB of VRAM).
MODELS = {
    "clef-flash": ("Cloudflare/clef-flash", "8bit"),
    "clef": ("Cloudflare/clef", "4bit"),
}
# The joint schema head reads lm_head's weights, and the vision encoder is small,
# so both stay in bf16.
SKIP = ["lm_head", "visual"]
QUANTS = {
    "8bit": BitsAndBytesConfig(load_in_8bit=True, llm_int8_skip_modules=SKIP),
    "4bit": BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        llm_int8_skip_modules=SKIP,
    ),
    "none": None,
}


def decode_image(data: str) -> Image.Image:
    """Decode a base64 image, with or without a ``data:`` URI prefix."""
    return Image.open(io.BytesIO(base64.b64decode(data.split(",", 1)[-1]))).convert("RGB")


def make_handler(model_name, answer):
    """Build a request handler that answers ``POST /v1/systemone`` with ``answer``."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/v1/systemone":
                return self.reply(404, {"error": f"unknown path {self.path}"})
            try:
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                request.setdefault("model", model_name)
                request["images"] = [decode_image(image) for image in request.get("images", [])]
                self.reply(200, answer(request))
            except (ValueError, KeyError, OSError) as error:
                self.reply(400, {"error": str(error)})
            except torch.OutOfMemoryError as error:
                torch.cuda.empty_cache()
                self.reply(507, {"error": f"out of GPU memory: {error}"})

        def reply(self, status, body):
            payload = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", choices=MODELS, default="clef-flash")
    parser.add_argument("--quant", choices=QUANTS, help="default: 8bit for clef-flash, 4bit for clef")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args()

    repo, default_quant = MODELS[args.model]
    path = snapshot_download(repo)
    sys.path.insert(0, path)
    from joint_schema_model import load_release_model, systemone

    model, processor = load_release_model(
        path, device="cuda", quantization_config=QUANTS[args.quant or default_quant]
    )
    handler = make_handler(args.model, lambda request: systemone(model, processor, request))
    print(f"{args.model} ready on http://{args.host}:{args.port}/v1/systemone", flush=True)
    HTTPServer((args.host, args.port), handler).serve_forever()


if __name__ == "__main__":
    main()
