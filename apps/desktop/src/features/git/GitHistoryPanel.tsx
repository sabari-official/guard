import { type ReactElement, useState } from "react";
import type {
  GitChangedFileItem,
  GitCommitItem,
  GitDiffResponse,
  ProjectGitOverviewResponse,
  VersionRecordSummary,
} from "@guardian/shared-types";

interface GitHistoryPanelProps {
  overview: ProjectGitOverviewResponse | null;
  versions: VersionRecordSummary[];
  saving: boolean;
  onRefreshGit: () => Promise<void>;
  onLoadGitDiff: (params: {
    commitSha?: string | null;
    filePath?: string | null;
  }) => Promise<GitDiffResponse>;
}

function fileStatusBadgeClass(status: GitChangedFileItem["status"]): string {
  if (status === "deleted" || status === "conflicted") return "locked";
  if (status === "added" || status === "untracked") return "ok";
  return "warn";
}

function formatIsoShort(iso: string): string {
  if (!iso) return "";
  return iso.replace("T", " ").slice(0, 19);
}

function renderDiffLines(diffText: string): ReactElement[] {
  return diffText.split("\n").map((line, index) => {
    let cls = "diff-line";
    if (line.startsWith("+") && !line.startsWith("+++")) {
      cls += " add";
    } else if (line.startsWith("-") && !line.startsWith("---")) {
      cls += " del";
    } else if (line.startsWith("@@") || line.startsWith("diff --git")) {
      cls += " hunk";
    }
    return (
      <div key={`${String(index)}-${line.slice(0, 16)}`} className={cls}>
        <span className="diff-gutter">{String(index + 1)}</span>
        <span>{line}</span>
      </div>
    );
  });
}

export function GitHistoryPanel({
  overview,
  versions,
  saving,
  onRefreshGit,
  onLoadGitDiff,
}: GitHistoryPanelProps): ReactElement {
  const currentScopeKey = `${overview?.project_id ?? ""}:${overview?.head_commit ?? ""}`;
  const [selectedCommitSha, setSelectedCommitSha] = useState<string | null>(null);
  const [diffState, setDiffState] = useState<{
    scopeKey: string;
    title: string;
    result: GitDiffResponse | null;
    error: string | null;
  } | null>(null);
  const [diffLoading, setDiffLoading] = useState(false);

  const commits = overview?.commits ?? [];
  const changedFiles = overview?.changed_files ?? [];
  const branches = overview?.branches ?? [];
  const tags = overview?.tags ?? [];
  const guardianVersions = overview?.guardian_versions ?? versions;

  const activeCommit: GitCommitItem | null =
    commits.find((c) => c.sha === selectedCommitSha) ?? commits[0] ?? null;

  const activeDiff = diffState && diffState.scopeKey === currentScopeKey ? diffState : null;
  const diffTitle = activeDiff?.title ?? "Select a changed file or commit to inspect its diff.";
  const diffResult = activeDiff?.result ?? null;
  const diffError = activeDiff?.error ?? null;

  const handleInspectDiff = async (
    label: string,
    params: { commitSha?: string | null; filePath?: string | null },
  ) => {
    setDiffLoading(true);
    setDiffState({ scopeKey: currentScopeKey, title: label, result: null, error: null });
    try {
      const res = await onLoadGitDiff(params);
      setDiffState({ scopeKey: currentScopeKey, title: label, result: res, error: null });
    } catch (error: unknown) {
      setDiffState({
        scopeKey: currentScopeKey,
        title: label,
        result: null,
        error: error instanceof Error ? error.message : "Failed to load Git diff.",
      });
    } finally {
      setDiffLoading(false);
    }
  };

  if (!overview) {
    return (
      <div className="status-card" aria-label="Git and Commit History">
        <div className="section-head">
          <h3>Git Version Control &amp; Commit History</h3>
          <button type="button" disabled={saving} onClick={() => void onRefreshGit()}>
            Refresh Git
          </button>
        </div>
        <p className="empty-note">Loading Git repository state and commit history...</p>
      </div>
    );
  }

  return (
    <div className="overview-stack" aria-label="Git and Commit History">
      <div className="status-card">
        <div className="section-head">
          <div>
            <h3>Git Version Control &amp; Commit History</h3>
            <p className="subtitle mono-num">
              {overview.is_git_repo
                ? `Branch: ${overview.branch ?? "detached"} · HEAD: ${
                    overview.head_commit ? overview.head_commit.slice(0, 10) : "unborn"
                  } · Branches: ${String(branches.length)} · Tags: ${String(tags.length)}`
                : "Workspace is not initialized as a Git repository."}
            </p>
          </div>
          <div className="inline-form">
            <span
              className={`badge ${
                !overview.is_git_repo ? "warn" : overview.is_dirty ? "warn" : "ok"
              }`}
            >
              {!overview.is_git_repo
                ? "NO GIT REPO"
                : overview.is_dirty
                  ? `${String(changedFiles.length)} UNCOMMITTED CHANGE(S)`
                  : "WORKING TREE CLEAN"}
            </span>
            {overview.is_git_repo && overview.is_dirty && (
              <button
                type="button"
                disabled={diffLoading}
                onClick={() => void handleInspectDiff("All uncommitted working tree changes", {})}
              >
                Inspect All Working Diffs
              </button>
            )}
            <button type="button" disabled={saving} onClick={() => void onRefreshGit()}>
              Refresh Git
            </button>
          </div>
        </div>

        {(branches.length > 0 || tags.length > 0) && (
          <div className="checkbox-bar" style={{ marginTop: "0.5rem" }}>
            {branches.map((br) => (
              <span key={br.name} className={`badge ${br.is_current ? "ok" : ""}`}>
                {br.is_current ? `* ${br.name}` : br.name} ({br.commit_sha})
              </span>
            ))}
            {tags.slice(0, 8).map((tag) => (
              <span key={tag} className="badge warn">
                tag: {tag}
              </span>
            ))}
          </div>
        )}
      </div>

      {overview.is_git_repo && (
        <div className="overview-split">
          <div className="status-card" aria-label="Working Tree File Changes">
            <div className="section-head">
              <h3>Working Tree File Changes ({changedFiles.length})</h3>
              <span className="subtitle">Modified, added, deleted &amp; untracked files</span>
            </div>
            {changedFiles.length === 0 ? (
              <p className="empty-note">Working tree matches HEAD with no uncommitted edits.</p>
            ) : (
              changedFiles.map((file) => (
                <div key={`${file.status}-${file.path}`} className="status-row">
                  <div>
                    <div className="mono" style={{ fontSize: "0.84rem" }}>
                      <strong>{file.path}</strong>
                      {file.previous_path ? ` <- ${file.previous_path}` : ""}
                    </div>
                    <div className="subtitle mono-num">
                      +{String(file.additions)} / -{String(file.deletions)}
                      {file.staged ? " · staged" : ""}
                      {file.unstaged ? " · unstaged" : ""}
                    </div>
                  </div>
                  <div className="inline-form">
                    <span className={`badge ${fileStatusBadgeClass(file.status)}`}>
                      {file.status.toUpperCase()}
                    </span>
                    <button
                      type="button"
                      disabled={diffLoading}
                      onClick={() =>
                        void handleInspectDiff(`Working Tree · ${file.path}`, {
                          filePath: file.path,
                        })
                      }
                    >
                      View Diff
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="status-card" aria-label="Commit History">
            <div className="section-head">
              <h3>Commit History ({commits.length})</h3>
              <span className="subtitle">Click any commit to see which files changed</span>
            </div>
            {commits.length === 0 ? (
              <p className="empty-note">No commits recorded on the current branch yet.</p>
            ) : (
              commits.map((commit) => {
                const isSelected = activeCommit?.sha === commit.sha;
                return (
                  <div
                    key={commit.sha}
                    className="status-row"
                    style={{
                      flexDirection: "column",
                      alignItems: "stretch",
                      gap: "0.45rem",
                      borderLeft: isSelected ? "3px solid var(--accent-fg)" : undefined,
                      paddingLeft: isSelected ? "0.65rem" : undefined,
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "flex-start",
                        gap: "0.75rem",
                      }}
                    >
                      <div>
                        <div>
                          <span className="mono-num" style={{ marginRight: "0.45rem" }}>
                            [{commit.short_sha}]
                          </span>
                          <strong>{commit.subject}</strong>
                        </div>
                        <div className="subtitle mono-num">
                          {commit.author_name} · {formatIsoShort(commit.authored_at)} ·{" "}
                          {String(commit.files_changed)} file(s) (+{String(commit.insertions)} / -
                          {String(commit.deletions)})
                        </div>
                        {commit.refs.length > 0 && (
                          <div className="checkbox-bar" style={{ marginTop: "0.25rem" }}>
                            {commit.refs.map((ref) => (
                              <span key={ref} className="badge ok">
                                {ref}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                      <div className="inline-form">
                        {commit.is_guardian_commit && (
                          <span className="badge ok">GUARDIAN LOCAL</span>
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedCommitSha(commit.sha);
                          }}
                        >
                          {isSelected ? "Selected" : "Files"}
                        </button>
                        <button
                          type="button"
                          disabled={diffLoading}
                          onClick={() => {
                            setSelectedCommitSha(commit.sha);
                            void handleInspectDiff(
                              `Commit ${commit.short_sha} · ${commit.subject}`,
                              { commitSha: commit.sha },
                            );
                          }}
                        >
                          Full Diff
                        </button>
                      </div>
                    </div>

                    {isSelected && commit.files.length > 0 && (
                      <div
                        style={{
                          marginTop: "0.25rem",
                          paddingTop: "0.35rem",
                          borderTop: "1px dashed var(--border-hairline)",
                        }}
                      >
                        <div className="subtitle" style={{ marginBottom: "0.25rem" }}>
                          Files changed in {commit.short_sha} ({commit.files.length}):
                        </div>
                        {commit.files.map((cf) => (
                          <div
                            key={`${commit.sha}-${cf.path}`}
                            style={{
                              display: "flex",
                              justifyContent: "space-between",
                              alignItems: "center",
                              gap: "0.5rem",
                              padding: "0.18rem 0",
                            }}
                          >
                            <span className="mono" style={{ fontSize: "0.8rem" }}>
                              {cf.path}
                              {cf.previous_path ? ` <- ${cf.previous_path}` : ""}{" "}
                              <span className="subtitle mono-num">
                                (+{String(cf.additions)} / -{String(cf.deletions)})
                              </span>
                            </span>
                            <div className="inline-form">
                              <span className={`badge ${fileStatusBadgeClass(cf.status)}`}>
                                {cf.status}
                              </span>
                              <button
                                type="button"
                                disabled={diffLoading}
                                onClick={() =>
                                  void handleInspectDiff(
                                    `Commit ${commit.short_sha} · ${cf.path}`,
                                    { commitSha: commit.sha, filePath: cf.path },
                                  )
                                }
                              >
                                Diff
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      <div className="status-card" aria-label="Diff Inspector">
        <div className="section-head">
          <div>
            <h3>File &amp; Commit Diff Viewer</h3>
            <p className="subtitle mono">{diffTitle}</p>
          </div>
          {diffResult && (
            <span className="badge ok">
              {diffResult.truncated ? "TRUNCATED (48KB MAX)" : "REDACTED READ-ONLY"}
            </span>
          )}
        </div>
        {diffLoading && <p className="subtitle">Loading redacted Git diff...</p>}
        {diffError && <p className="subtitle">{diffError}</p>}
        {!diffLoading && !diffError && diffResult && (
          <div className="diff-surface" role="region" aria-label="Redacted Git Diff Output">
            {diffResult.diff_text.trim() ? (
              renderDiffLines(diffResult.diff_text)
            ) : (
              <p className="empty-note">No textual diff lines for this selection.</p>
            )}
          </div>
        )}
        {!diffLoading && !diffError && !diffResult && (
          <p className="empty-note">
            Choose &ldquo;View Diff&rdquo; on a working tree file or &ldquo;Full Diff / Diff&rdquo;
            on any commit to inspect exact line changes safely.
          </p>
        )}
      </div>

      <div className="status-card" aria-label="Guardian Local Version Ledger">
        <div className="section-head">
          <h3>Guardian Local Version Ledger ({guardianVersions.length})</h3>
          <span className="subtitle">Local-only repair commits &amp; pre-apply snapshots</span>
        </div>
        {guardianVersions.length === 0 ? (
          <p className="empty-note">No Guardian-applied repair commits recorded yet.</p>
        ) : (
          guardianVersions.map((ver) => {
            const commitSha = ver.git_commit_sha;
            return (
              <div key={ver.id} className="status-row">
                <div>
                  <strong>{ver.versioning_mode}</strong>
                  {ver.git_branch ? ` · Branch: ${ver.git_branch}` : ""}
                  {ver.git_tag ? ` · Tag: ${ver.git_tag}` : ""}
                  <div className="subtitle mono-num">
                    Commit: {commitSha ?? "Snapshot only"} · Remote Push:{" "}
                    {ver.pushed_to_remote ? "Yes" : "Never (Local Only)"}
                  </div>
                </div>
                {commitSha ? (
                  <button
                    type="button"
                    disabled={diffLoading}
                    onClick={() =>
                      void handleInspectDiff(`Guardian Commit ${commitSha.slice(0, 8)}`, {
                        commitSha,
                      })
                    }
                  >
                    Inspect Commit
                  </button>
                ) : (
                  <span className="badge ok">SNAPSHOT</span>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
