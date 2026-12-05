{
  description = "Advent of Code 2026 Python TUI & workspace";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs =
    { self, nixpkgs }:
    let
      supportedSystems = [
        "x86_64-linux"
        "aarch64-linux"
        "aarch64-darwin"
      ];
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;
    in
    {
      packages = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          python = pkgs.python3;

          # Python interpreter used to run and test your AoC solutions.
          # Uncomment or add helper libraries you want available in your solutions.
          solutionPython = python.withPackages (
            ps: with ps; [
              pytest
              # numpy
              # networkx
              # scipy
              # sympy
              # z3-solver
            ]
          );

          aoc-tui = python.pkgs.buildPythonApplication {
            pname = "aoc-tui";
            version = "0.2.0";

            # Only include app sources & app tests so user AoC solutions never
            # trigger rebuilds of the TUI derivation.
            src = pkgs.lib.fileset.toSource {
              root = ./.;
              fileset = pkgs.lib.fileset.unions [
                ./pyproject.toml
                ./src
                (pkgs.lib.fileset.maybeMissing ./tests/test_aoc_tui.py)
              ];
            };

            pyproject = true;

            build-system = with python.pkgs; [
              setuptools
            ];

            dependencies = with python.pkgs; [
              beautifulsoup4
              httpx
              markdownify
              pygments
              rich
              textual
            ];

            nativeCheckInputs = with python.pkgs; [
              pytestCheckHook
            ];

            doCheck = true;
            pythonImportsCheck = [ "aoc_tui" ];

            makeWrapperArgs = [
              "--set-default"
              "AOC_SOLUTION_PYTHON"
              "${solutionPython}/bin/python3"
            ];

            meta = with pkgs.lib; {
              description = "TUI for solving Advent of Code in Python";
              mainProgram = "aoc-tui";
              license = licenses.mit;
            };
          };
        in
        {
          default = aoc-tui;
          aoc-tui = aoc-tui;
          solution-python = solutionPython;
        }
      );

      apps = forAllSystems (system: {
        default = {
          type = "app";
          program = nixpkgs.lib.getExe self.packages.${system}.default;
        };
      });

      checks = forAllSystems (system: {
        aoc-tui = self.packages.${system}.default;
      });

      devShells = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          selfPkgs = self.packages.${system};
        in
        {
          default = pkgs.mkShell {
            packages = [
              selfPkgs.default
              selfPkgs.solution-python
              pkgs.ruff
            ];
            shellHook = ''
              export AOC_SOLUTION_PYTHON="${selfPkgs.solution-python}/bin/python3"
            '';
          };
        }
      );
    };
}
