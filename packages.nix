{
  pkgs,
  unstablePkgs,
  customPkgs,
  mdcodecat,
  ntok,
  environment ? "desktop",
  ...
}:
with pkgs;
let
  inherit (lib) optionals;
  inherit (stdenv.hostPlatform) isLinux isDarwin;

  prefer = package: {
    inherit package;
    preferNix = true;
  };

  # Each group starts with shared packages, followed by OS-specific additions.
  # Core packages needed everywhere
  core = [
    hello
    mdcodecat
    ntok
    htop
    fortune
    nixfmt
    zsh
    fzf
    bat
    fd
    eza
    ripgrep
    tree
    shellcheck
    tmux
    jq
    zoxide
    (python3.withPackages (ps: [ ps.selenium ]))
    dnsutils
    bc
  ]
  ++ optionals isLinux [
    xclip
    xsel
    xcape
    util-linux
  ];

  # Development tools
  development = [
    ruby
    uv
    elan
    crane
    podman
    git-filter-repo
    git-lfs
    (prefer git)
    awscli2
    oauth2c
    claude-code

    antigravity
    grok-build
    (unstablePkgs.codex.overrideAttrs (old: {
      # nixpkgs' cargo setup hook forces *-sys crates onto system libraries,
      # but the codex package doesn't provide them.
      buildInputs =
        old.buildInputs
        ++ (with unstablePkgs; [
          aws-lc
          jemalloc
          oniguruma
          sqlite
          zlib
          zstd
        ]);
    }))
    bazel-buildtools
    gh
    acli
    opencode
    pi-coding-agent
    nodejs
    tcpdump
    speedtest-cli
    mtr
    aria2
  ]
  ++ optionals isLinux [
    upower
    dmidecode
    iw
    ethtool
    lm_sensors
    pciutils
    usbutils
    nvme-cli
    smartmontools
    powertop
    iotop
    strace
  ];

  # Desktop environment packages
  desktop = [
    mermaid-cli
    qrcode
    telegram-desktop
    pinta
    (prefer firefox)
    qbittorrent
    browsh
    mpv
    imagemagick
    yt-dlp
    vlc
    texliveFull
    emacs

    (import ./packages/llm.nix { inherit pkgs; })
  ]
  ++ optionals isLinux [
    discord
    (prefer google-chrome)
    geckodriver
    zoom-us
    sxhkd
    redshift
    dwmblocks
    cheese
    wine
    winetricks
    scrot
    sxiv
    pavucontrol
    pulsemixer
    brightnessctl
    zathura
    customPkgs.dmenu
    clipmenu
    dwm
    st
    xscreensaver
    lightlocker
    xlockmore
    physlock
    (ffmpeg.override { withXcb = true; })
    slop
    # This nixpkgs Ghostty package is Linux-only; install the macOS app separately.
    # Let ncurses win the collision with Ghostty's terminfo entry.
    (lib.lowPrio ghostty)
    peek
    devour
    pamixer
    steam-run-free
  ]
  ++ optionals isDarwin [
    ffmpeg
  ];

  gpu = [
    (llama-cpp.override { cudaSupport = true; })
  ];

  # Fonts
  fonts = [
    noto-fonts
    noto-fonts-cjk-sans
    noto-fonts-color-emoji
    liberation_ttf
    fira-code
    fira-code-symbols
    mplus-outline-fonts.githubRelease
    proggyfonts
    ubuntu-classic
    jetbrains-mono
  ]
  # Just the Nerd Font icon/glyph font — pairs with the real families above
  # (JetBrains Mono, Fira Code, Noto, etc.) so terminal icons work without
  # pulling in ~50 full patched nerd-font packages.
  ++ [
    nerd-fonts.symbols-only
  ];

  # System utilities (might not be needed on all systems)
  system = [
    cowsay
    perl
    ncurses
    zig

  ]
  ++ optionals isLinux [
    glibcLocales
    locale
  ];

  # Environment-specific package sets
  environments = {
    minimal = core;
    server = core ++ development;
    desktop = core ++ development ++ desktop ++ fonts ++ system;
    gpu_desktop = core ++ development ++ desktop ++ fonts ++ system ++ gpu;
    headless = core ++ development ++ system;
  };

  selected = map (
    entry:
    if lib.isDerivation entry then
      {
        package = entry;
        preferNix = false;
      }
    else
      entry
  ) environments.${environment};
in
{
  packages = map (entry: entry.package) selected;
  preferredPackages = map (entry: entry.package) (builtins.filter (entry: entry.preferNix) selected);
}
