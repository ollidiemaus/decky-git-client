// History: a Repository's commits, and the files one of them changed. Only for
// looking (ADR 0001): nothing here contacts the remote or changes the Repository.
import {
  DialogBody,
  DialogButton,
  DialogHeader,
  Field,
  Focusable,
  ModalRoot,
  Spinner,
} from "@decky/ui";
import { useEffect, useRef, useState } from "react";
import {
  CommitFiles,
  commitFiles,
  History,
  history,
  HistoryCommit,
  Repository,
  Result,
} from "./backend";
import { relativeDate, STATUS_NAMES } from "./format";

const MARKERS = { incoming: "not pulled yet", unpushed: "unpushed", pushed: "" } as const;

/** A callable's result, or a failure result if the call itself threw. */
async function settle<R extends Result>(call: () => Promise<R>): Promise<R> {
  try {
    return await call();
  } catch (e) {
    return { ok: false, error: "internal", message: `Unexpected error: ${e}` } as R;
  }
}

function Problem({ result }: { result: Result }) {
  return <Field label="Can't show this" description={result.message} focusable />;
}

function CommitRow({ commit, onOpen }: { commit: HistoryCommit; onOpen: () => void }) {
  const marker = MARKERS[commit.state];
  return (
    <Field
      label={commit.subject}
      description={`${relativeDate(commit.time)} · ${commit.author}`}
      padding="compact"
      highlightOnFocus
      focusable
      onActivate={onOpen}
      onClick={onOpen}
    >
      {marker && <span style={{ whiteSpace: "nowrap", opacity: 0.8 }}>{marker}</span>}
    </Field>
  );
}

function CommitList({
  result,
  onOpen,
}: {
  result: History | undefined;
  onOpen: (commit: HistoryCommit) => void;
}) {
  if (!result) return <Spinner style={{ width: 32, height: 32 }} />;
  if (!result.ok) return <Problem result={result} />;
  if (result.commits.length === 0) return <Field label="No commits yet" focusable />;
  return (
    <>
      {result.commits.map((commit) => (
        <CommitRow key={commit.hash} commit={commit} onOpen={() => onOpen(commit)} />
      ))}
    </>
  );
}

function FileList({
  commit,
  result,
  onBack,
}: {
  commit: HistoryCommit;
  result: CommitFiles | undefined;
  onBack: () => void;
}) {
  return (
    // B goes back to the list here instead of closing History.
    <Focusable
      onCancel={(e) => {
        e.stopPropagation();
        onBack();
      }}
    >
      <DialogButton onClick={onBack}>← All commits</DialogButton>
      <Field
        label={commit.subject}
        description={`${relativeDate(commit.time)} · ${commit.author}`}
        padding="compact"
      />
      {!result && <Spinner style={{ width: 32, height: 32 }} />}
      {result && !result.ok && <Problem result={result} />}
      {result?.ok && result.files.length === 0 && <Field label="No files changed" focusable />}
      {result?.ok &&
        result.files.map((file) => (
          <Field
            key={file.path}
            label={`${file.status}  ${file.path}`}
            description={STATUS_NAMES[file.status]}
            padding="compact"
            focusable
          />
        ))}
    </Focusable>
  );
}

export function HistoryModal({ repo, closeModal }: { repo: Repository; closeModal?: () => void }) {
  const [commits, setCommits] = useState<History>();
  const [open, setOpen] = useState<HistoryCommit | null>(null);
  const [files, setFiles] = useState<CommitFiles>();
  const opened = useRef<string | null>(null);

  useEffect(() => {
    void settle(() => history(repo.id)).then(setCommits);
  }, [repo.id]);

  const openCommit = async (commit: HistoryCommit) => {
    opened.current = commit.hash;
    setOpen(commit);
    setFiles(undefined);
    const result = await settle(() => commitFiles(repo.id, commit.hash));
    if (opened.current === commit.hash) setFiles(result);
  };

  const back = () => {
    opened.current = null;
    setOpen(null);
  };

  const branch = commits?.ok ? commits.branch ?? "detached HEAD" : null;
  return (
    <ModalRoot closeModal={closeModal} bAllowFullSize>
      <DialogHeader>
        History of {repo.name}
        {branch && ` · ${branch}`}
      </DialogHeader>
      <DialogBody>
        {open ? (
          <FileList commit={open} result={files} onBack={back} />
        ) : (
          <CommitList result={commits} onOpen={(commit) => void openCommit(commit)} />
        )}
      </DialogBody>
    </ModalRoot>
  );
}
