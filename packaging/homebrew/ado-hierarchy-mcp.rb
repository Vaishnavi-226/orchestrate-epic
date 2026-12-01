# TEMPLATE for the Homebrew tap formula (the tap is a separate repository).
# Not used until a release exists. After tagging, copy the url/sha256/version that the
# release workflow prints in its job summary, and commit this file to the tap repo.
class AdoHierarchyMcp < Formula
  desc "Read-only Azure DevOps MCP server and the orchestrate_epic skills for Claude Code"
  homepage "https://github.com/Vaishnavi-226/ado-hierarchy-mcp"
  url "https://github.com/Vaishnavi-226/ado-hierarchy-mcp/releases/download/vX.Y.Z/ado-hierarchy-mcp-macos-arm64.tar.gz"
  sha256 "REPLACE_WITH_SHA256"
  version "X.Y.Z"

  def install
    bin.install "ado-hierarchy-mcp"
    (share/"ado-hierarchy-mcp").install "skills"
  end

  def caveats
    <<~EOS
      Finish the setup (token, skills, registration with Claude Code):
        ado-hierarchy-mcp setup
    EOS
  end

  test do
    assert_match "usage", shell_output("#{bin}/ado-hierarchy-mcp bogus 2>&1", 2)
  end
end
