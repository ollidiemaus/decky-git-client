import {
  ButtonItem,
  DialogButton,
  Field,
  Focusable,
  NavEntryPositionPreferences,
  PanelSection,
  PanelSectionRow,
  staticClasses,
} from "@decky/ui";
import { definePlugin, FileSelectionType, openFilePicker, toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { FaCodeBranch } from "react-icons/fa";
import { addRepository, listRepositories, Repository, sync } from "./backend";
import { runningNote, summary } from "./format";
import { watchLinkedGames } from "./linkedGames";
import { RepositoryPage } from "./RepositoryPage";
import { loadStatus, onRepositoriesChanged, repoState, runAction, useRepoStates } from "./store";

const START_FOLDER = "/home/deck";

// Two buttons share the panel's width; DialogButton's own minimum width would overflow it.
const HALF_WIDTH = { flex: 1, minWidth: 0 };

function RepositoryList({
  repositories,
  onOpen,
  onAdded,
}: {
  repositories: Repository[];
  onOpen: (repo: Repository) => void;
  onAdded: () => void;
}) {
  useRepoStates();

  const add = async () => {
    let path: string;
    try {
      const picked = await openFilePicker(FileSelectionType.FOLDER, START_FOLDER, false, true);
      path = picked.realpath || picked.path;
    } catch {
      return; // picker closed without choosing
    }
    const result = await addRepository(path);
    toaster.toast({ title: "Git Client", body: result.message });
    if (result.ok) onAdded();
  };

  return (
    <PanelSection title="Repositories">
      {repositories.length === 0 && (
        <PanelSectionRow>
          <Field
            label="No Repositories yet"
            description="Add a folder that is already a git checkout. Clone it, set up keys and your git name and email in Desktop Mode."
            focusable
          />
        </PanelSectionRow>
      )}
      {repositories.map((repo) => {
        const { busy, lastError, status } = repoState(repo.id);
        const note = runningNote(repo);
        return (
          <PanelSectionRow key={repo.id}>
            <Field
              childrenLayout="below"
              childrenContainerWidth="max"
              label={repo.name}
              description={
                <>
                  <div>{busy ? "Working…" : summary(status, repo.exists)}</div>
                  {note && <div>{note}</div>}
                  {lastError && <div style={{ color: "#ff6b6b" }}>{lastError}</div>}
                </>
              }
            >
              {/* Entering a row lands on Sync, the action used most, so Syncing several in a row is just down and A. */}
              <Focusable
                flow-children="horizontal"
                navEntryPreferPosition={NavEntryPositionPreferences.LAST}
                style={{ display: "flex", gap: 8 }}
              >
                <DialogButton style={HALF_WIDTH} onClick={() => onOpen(repo)}>
                  Open
                </DialogButton>
                <DialogButton
                  style={HALF_WIDTH}
                  disabled={busy || !repo.exists}
                  onClick={() => void runAction(repo, () => sync(repo.id))}
                >
                  Sync
                </DialogButton>
              </Focusable>
            </Field>
          </PanelSectionRow>
        );
      })}
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={add}>
          Add Repository
        </ButtonItem>
      </PanelSectionRow>
    </PanelSection>
  );
}

function Content() {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [openId, setOpenId] = useState<string | null>(null);

  const reload = async () => {
    const result = await listRepositories();
    setRepositories(result.repositories);
    for (const repo of result.repositories) {
      if (repo.exists && !repoState(repo.id).busy) void loadStatus(repo.id);
    }
  };

  useEffect(() => {
    void reload();
    return onRepositoriesChanged(() => void reload());
  }, []);

  const open = repositories.find((r) => r.id === openId);
  if (open) {
    return (
      <RepositoryPage
        key={open.id}
        repo={open}
        onBack={() => setOpenId(null)}
        onChanged={() => void reload()}
      />
    );
  }
  return (
    <RepositoryList
      repositories={repositories}
      onOpen={(repo) => setOpenId(repo.id)}
      onAdded={() => void reload()}
    />
  );
}

export default definePlugin(() => {
  const stopWatching = watchLinkedGames();
  return {
    name: "Git Client",
    titleView: <div className={staticClasses.Title}>Git Client</div>,
    content: <Content />,
    icon: <FaCodeBranch />,
    onDismount: stopWatching,
  };
});
