{
  description = "Serve Cloudflare's Clef decision models locally over HTTP";

  inputs.nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      pkgs = nixpkgs.legacyPackages.x86_64-linux;
      # uv's managed Python is a plain glibc build, so the PyTorch CUDA wheels
      # load the host's NVIDIA driver without any LD_LIBRARY_PATH plumbing.
      uvEnv = { UV_PYTHON_PREFERENCE = "only-managed"; };
    in {
      packages.x86_64-linux.default = pkgs.writeShellApplication {
        name = "clef-serve";
        runtimeInputs = [ pkgs.uv ];
        runtimeEnv = uvEnv;
        # The project lives in the read-only store, so the venv goes in the cache.
        text = ''
          export UV_PROJECT_ENVIRONMENT="''${XDG_CACHE_HOME:-$HOME/.cache}/clef/venv"
          exec uv run --frozen --project ${self} python ${self}/serve.py "$@"
        '';
      };

      packages.x86_64-linux.ask =
        pkgs.writers.writePython3Bin "clef-ask" { flakeIgnore = [ "E501" ]; } ./ask.py;

      devShells.x86_64-linux.default = pkgs.mkShell {
        packages = [ pkgs.uv ];
        env = uvEnv;
      };
    };
}
