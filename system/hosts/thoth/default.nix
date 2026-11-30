{ config, ... }:

# Host: thoth, the NUC mini PC (hermes agent, TV-connected).
{
  imports = [
    ../../common.nix
    ./hardware-configuration.nix
  ];

  networking.hostName = "thoth";

  pwl.username = "thoth";

  # First release installed on this machine; never change it.
  system.stateVersion = "26.05";

  # Add compress=zstd and noatime to the btrfs entries in hardware-configuration.nix.
  services.btrfs.autoScrub = {
    enable = true;
    interval = "monthly";
  };

  services.xserver.videoDrivers = [ "nvidia" ];
  hardware.nvidia = {
    modesetting.enable = true;
    open = true;
    nvidiaSettings = true;
  };

  # Music server: Navidrome, fronted by yt-proxy (~/yt-proxy on p53), which adds YouTube to it
  # and is the only part reachable, from the tailnet only.
  services.navidrome = {
    enable = true;
    settings.MusicFolder = "/srv/music";
  };
  systemd.tmpfiles.rules = [ "d /srv/music 0755 thoth users -" ];
  services.yt-proxy = {
    enable = true;
    host = "0.0.0.0";
  };
  networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ config.services.yt-proxy.port ];

  # hermes runs as user services; keep them alive without a login session.
  users.users.thoth.linger = true;
  nix.settings.trusted-users = [
    "root"
    "thoth"
  ];
}
