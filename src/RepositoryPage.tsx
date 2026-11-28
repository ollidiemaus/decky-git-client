import {
  ButtonItem,
  Field,
  PanelSection,
  PanelSectionRow,
  showModal,
  TextField,
} from "@decky/ui";
import { useEffect, useState } from "react";
import {
  previewCommitMessage,
  pull,
  push,
  refresh,
  Repository,
  resetPreview,
  setDefaultCommitMessage,
  sync,
} from "./backend";
import { summary } from "./format";
import { CommitModal, RemoveModal, ResetModal } from "./modals";
import { loadStatus, repoState, runAction, useRepoStates } from "./store";

const STATUS_NAMES = { M: "modified", A: "added", D: "deleted", "?": "untracked" } as const;

export function RepositoryPage({
  repo,
  onBack,
  onChanged,
}: {
  repo: Repository;
  onBack: () => void;
  onChanged: () => void;
}) {
  useRepoStates();
  const { busy, lastError, status } = repoState(repo.id);
  const [message, setMessage] = useState(repo.default_commit_message);

  useEffect(() => {
    if (repo.exists) void loadStatus(repo.id);
  }, [repo.id]);

  const openCommit = async () => {
    const preview = await runAction(repo, () => previewCommitMessage(repo.id), { preview: true });
    if (preview?.ok) {
      showModal(<CommitModal repo={repo} initialMessage={preview.commit_message} />);
    }
  };

  const openReset = async () => {
    const preview = await runAction(repo, () => resetPreview(repo.id), { preview: true });
    if (preview?.ok) showModal(<ResetModal repo={repo} preview={preview} />);
  };

  const saveMessage = async () => {
    const result = await runAction(repo, () => setDefaultCommitMessage(repo.id, message));
    if (result?.ok) onChanged();
  };

  const disabled = busy || !repo.exists;

  return (
    <>
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onBack}>
            ← All Repositories
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title={repo.name}>
        <PanelSectionRow>
          <Field label={summary(status, repo.exists)} description={repo.path} focusable />
        </PanelSectionRow>
        {lastError && (
          <PanelSectionRow>
            <Field label="Last error" description={lastError} focusable />
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={disabled} onClick={() => runAction(repo, () => sync(repo.id))}>
            Sync
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={disabled} onClick={openCommit}>
            Commit all
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={disabled} onClick={() => runAction(repo, () => pull(repo.id))}>
            Pull
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={disabled} onClick={() => runAction(repo, () => push(repo.id))}>
            Push
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={disabled} onClick={() => runAction(repo, () => refresh(repo.id))}>
            Refresh
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={disabled} onClick={openReset}>
            Reset to remote
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Changed files">
        {status?.ok && status.files.length === 0 && (
          <PanelSectionRow>
            <Field label="Nothing to commit" focusable />
          </PanelSectionRow>
        )}
        {status?.ok &&
          status.files.map((file) => (
            <PanelSectionRow key={file.path}>
              <Field
                label={`${file.status}  ${file.path}`}
                description={STATUS_NAMES[file.status]}
                padding="compact"
                focusable
              />
            </PanelSectionRow>
          ))}
      </PanelSection>

      <PanelSection title="Default commit message">
        <PanelSectionRow>
          <TextField
            description="{date}, {time} and {host} are filled in when you commit."
            value={message}
            onChange={(e) => setMessage(e.target.value)}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy || !message.trim() || message === repo.default_commit_message}
            onClick={saveMessage}
          >
            Save message
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy}
            onClick={() =>
              showModal(<RemoveModal repo={repo} onRemoved={() => { onChanged(); onBack(); }} />)
            }
          >
            Remove from list
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}
