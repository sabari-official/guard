import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ProjectGitOverviewResponse } from "@guardian/shared-types";
import { GitHistoryPanel } from "./GitHistoryPanel";

const SAMPLE_OVERVIEW: ProjectGitOverviewResponse = {
  project_id: "proj-1",
  is_git_repo: true,
  branch: "main",
  head_commit: "abcdef1234567890",
  is_dirty: true,
  branches: [{ name: "main", commit_sha: "abcdef1", is_current: true }],
  tags: ["v0.1.0"],
  changed_files: [
    {
      path: "src/app.py",
      status: "modified",
      previous_path: null,
      staged: false,
      unstaged: true,
      additions: 3,
      deletions: 1,
    },
  ],
  commits: [
    {
      sha: "abcdef1234567890",
      short_sha: "abcdef1",
      author_name: "Guardian AI",
      authored_at: "2026-12-23T12:00:00+00:00",
      subject: "fix(guardian): guard null input",
      refs: ["HEAD -> main"],
      is_guardian_commit: true,
      files_changed: 1,
      insertions: 2,
      deletions: 1,
      files: [
        {
          path: "src/validator.py",
          status: "modified",
          previous_path: null,
          staged: false,
          unstaged: false,
          additions: 2,
          deletions: 1,
        },
      ],
    },
  ],
  guardian_versions: [],
};

describe("GitHistoryPanel", () => {
  it("renders working tree file changes, commit history, and loads redacted diffs", async () => {
    const onLoadGitDiff = vi.fn().mockResolvedValue({
      target: "working-tree",
      file_path: "src/app.py",
      diff_text: "--- a/src/app.py\n+++ b/src/app.py\n@@ -1,1 +1,2 @@\n+print('fixed')",
      truncated: false,
    });
    const onRefreshGit = vi.fn().mockResolvedValue(undefined);

    render(
      <GitHistoryPanel
        overview={SAMPLE_OVERVIEW}
        versions={[]}
        saving={false}
        onRefreshGit={onRefreshGit}
        onLoadGitDiff={onLoadGitDiff}
      />,
    );

    expect(screen.getByText(/src\/app\.py/)).toBeInTheDocument();
    expect(screen.getByText(/fix\(guardian\): guard null input/)).toBeInTheDocument();
    expect(screen.getByText(/src\/validator\.py/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "View Diff" }));
    await waitFor(() => {
      expect(onLoadGitDiff).toHaveBeenCalledWith({ filePath: "src/app.py" });
    });
    expect(screen.getByText(/\+print\('fixed'\)/)).toBeInTheDocument();
  });
});
