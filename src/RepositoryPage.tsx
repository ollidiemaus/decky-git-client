import {
  ButtonItem,
  Field,
  PanelSection,
  PanelSectionRow,
  showModal,
  TextField,
} from "@decky/ui";
import { toaster } from "@decky/api";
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
import { STATUS_NAMES, summary } from "./format";
import { HistoryModal } from "./HistoryModal";
import { CommitModal, RemoveModal, ResetModal } from "./modals";
import { loadStatus, repoState, runAction, useRepoStates } from "./store";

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

  // Saving a setting is not a git action: it doesn't clear the row's last error.
  const saveMessage = async () => {
    const result = await setDefaultCommitMessage(repo.id, message);
    toaster.toast({ title: `Git Client: ${repo.name}`, body: result.message });
    if (result.ok) onChanged();
  };

  const disabled = busy || !repo.exists;
  const actions: [string, () => unknown][] = [
    ["Sync", () => runAction(repo, () => sync(repo.id))],
    ["Commit all", openCommit],
    ["Pull", () => runAction(repo, () => pull(repo.id))],
    ["Push", () => runAction(repo, () => push(repo.id))],
    ["Refresh", () => runAction(repo, () => refresh(repo.id))],
    ["Reset to remote", openReset],
  ];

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
        {actions.map(([label, run]) => (
          <PanelSectionRow key={label}>
            <ButtonItem layout="below" disabled={disabled} onClick={() => void run()}>
              {label}
            </ButtonItem>
          </PanelSectionRow>
        ))}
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

      {/* Only for looking: not an action, so it works while one runs and leaves Last error alone. */}
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={!repo.exists}
            onClick={() => showModal(<HistoryModal repo={repo} />)}
          >
            History
          </ButtonItem>
        </PanelSectionRow>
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
