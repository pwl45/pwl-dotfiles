{
  description = "Home Manager configuration";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable"; # Note: default is currently unstable, but leaving this so we can pin to nixpkgs stable when/if we want to.
    nixpkgs-unstable.url = "github:nixos/nixpkgs/nixos-unstable";
    home-manager = {
      url = "github:nix-community/home-manager"; # Remove release-24.05 to use latest
      inputs.nixpkgs.follows = "nixpkgs"; # Changed to follow unstable
    };
    nixvim = {
      url = "github:nix-community/nixvim"; # Remove nixos-24.05 to use latest
      # Deliberately NOT following our nixpkgs: nixvim's modules are coupled to
      # the nixpkgs it pins/tests against, so let it use its own (which tracks
      # unstable anyway). Overriding it is unsupported and triggers a warning.
    };
    custom-dwmblocks.url = "github:pwl45/pwl-dwmblocks";
    custom-dwmblocks.flake = false;
    custom-dmenu.url = "github:pwl45/dmenu-flexipatch";
    custom-dmenu.flake = false;
    custom-dwm.url = "github:pwl45/pwl-dwm";
    custom-st.url = "github:pwl45/pwl-st";
    custom-st.flake = false;
    custom-dwm.flake = false;
    hermes-agent = {
      url = "github:NousResearch/hermes-agent";
      inputs.nixpkgs.follows = "nixpkgs"; # Reuse our nixpkgs to avoid a second copy
    };
  };

  outputs =
    {
      nixpkgs,
      home-manager,
      custom-dwmblocks,
      custom-dmenu,
      custom-dwm,
      custom-st,
      nixvim,
      nixpkgs-unstable,
      hermes-agent,
      ...
    }:
    let
      mkHomeConfiguration =
        {
          username,
          system,
          environment,
          hermes,
          hostname,
          terminalFontPixels ? null,
        }:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          customPkgs = nixpkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isLinux {
            dmenu = pkgs.callPackage custom-dmenu { };
          };
        in
        home-manager.lib.homeManagerConfiguration {
          inherit pkgs;
          extraSpecialArgs = {
            inherit custom-dwmblocks;
            inherit custom-dmenu;
            inherit custom-dwm;
            inherit custom-st;
            inherit nixvim;
            inherit system;
            # Bundle messaging dependencies because the Nix store is read-only.
            hermesAgent =
              if hermes && pkgs.stdenv.hostPlatform.isLinux then
                hermes-agent.packages.${system}.messaging
              else
                null;
            inherit customPkgs; # Pass the custom packages to home.nix
            inherit username hostname environment terminalFontPixels;
            unstablePkgs = nixpkgs-unstable.legacyPackages.${system};
          };
          modules = [ ./home.nix ];
        };

      hosts = builtins.fromJSON (builtins.readFile ./hosts.json);

      environments = [
        "desktop"
        "headless"
        "server"
        "minimal"
      ];

      homeEntries =
        {
          username,
          system,
          hostname,
          defaultEnvironment,
          hermes,
          terminalFontPixels ? null,
        }:
        let
          entry =
            environment:
            nixpkgs.lib.nameValuePair
              "${username}@${hostname}${nixpkgs.lib.optionalString (environment != null) "-${environment}"}"
              (mkHomeConfiguration {
                inherit
                  username
                  hostname
                  system
                  terminalFontPixels
                  hermes
                  ;
                environment = if environment == null then defaultEnvironment else environment;
              });
        in
        [ (entry null) ] ++ map entry environments;

      hostHomeConfigurations = builtins.listToAttrs (
        nixpkgs.lib.concatMap (
          hostname:
          let
            host = hosts.${hostname};
          in
          nixpkgs.lib.concatMap (
            username:
            let
              user = host.users.${username};
            in
            homeEntries {
              inherit username hostname;
              inherit (host) system;
              inherit (user) defaultEnvironment;
              hermes = host.hermes or false;
              terminalFontPixels = host.terminalFontPixels or null;
            }
          ) (builtins.attrNames host.users)
        ) (builtins.attrNames hosts)
      );
    in
    {
      homeConfigurations = hostHomeConfigurations;
    };
}
