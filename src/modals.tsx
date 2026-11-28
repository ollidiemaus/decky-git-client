import { ConfirmModal, TextField } from "@decky/ui";
import { useState } from "react";
import { commitAll, removeRepository, Repository, ResetPreview, resetToRemote } from "./backend";
import { forget, runAction } from "./store";

interface ModalProps {
  closeModal?: () => void;
}

/** Commit all: starts with the filled-in Default commit message, editable. */
export function CommitModal({
  repo,
  initialMessage,
  closeModal,
}: ModalProps & { repo: Repository; initialMessage: string }) {
  const [message, setMessage] = useState(initialMessage);
  return (
    <ConfirmModal
      strTitle={`Commit all in ${repo.name}`}
      strOKButtonText="Commit"
      closeModal={closeModal}
      bOKDisabled={!message.trim()}
      onOK={() => {
        void runAction(repo, () => commitAll(repo.id, message));
      }}
    >
      <TextField
        label="Commit message"
        value={message}
        focusOnMount
        onChange={(e) => setMessage(e.target.value)}
      />
    </ConfirmModal>
  );
}

/** Reset to remote: says what will be lost and asks to confirm. */
export function ResetModal({
  repo,
  preview,
  closeModal,
}: ModalProps & { repo: Repository; preview: ResetPreview }) {
  return (
    <ConfirmModal
      strTitle={`Reset ${repo.name} to ${preview.upstream}?`}
      strDescription={`${preview.message}. Untracked files the remote doesn't have are deleted too; ignored files are kept. This can't be undone.`}
      strOKButtonText="Reset to remote"
      bDestructiveWarning
      closeModal={closeModal}
      onOK={() => {
        void runAction(repo, () => resetToRemote(repo.id));
      }}
    />
  );
}

/** Remove only takes the Repository off the list; nothing on disk is touched. */
export function RemoveModal({
  repo,
  onRemoved,
  closeModal,
}: ModalProps & { repo: Repository; onRemoved: () => void }) {
  return (
    <ConfirmModal
      strTitle={`Remove ${repo.name}?`}
      strDescription={`${repo.path} stays on disk exactly as it is. Only the plugin forgets it.`}
      strOKButtonText="Remove"
      closeModal={closeModal}
      onOK={async () => {
        const result = await runAction(repo, () => removeRepository(repo.id));
        if (result?.ok) {
          forget(repo.id);
          onRemoved();
        }
      }}
    />
  );
}
