# TEMPLATE for the Homebrew tap formula (the tap is a separate repository).
# Not used until a release exists. After tagging, copy the url/sha256/version that the
# release workflow prints in its job summary, and commit this file to the tap repo.
class OrchestrateEpic < Formula
  desc "The orchestrate_epic Claude Code skill, its companion skill and the Azure DevOps hierarchy server it needs"
  homepage "https://github.com/Vaishnavi-226/orchestrate-epic"
  url "https://github.com/Vaishnavi-226/orchestrate-epic/releases/download/vX.Y.Z/orchestrate-epic-macos-arm64.tar.gz"
  sha256 "REPLACE_WITH_SHA256"
  version "X.Y.Z"

  def install
    bin.install "orchestrate-epic"
    (share/"orchestrate-epic").install "skills"
  end

  def caveats
    <<~EOS
      Finish the setup (token, skills, registration with Claude Code):
        orchestrate-epic setup
    EOS
  end

  test do
    assert_match "usage", shell_output("#{bin}/orchestrate-epic bogus 2>&1", 2)
  end
end
