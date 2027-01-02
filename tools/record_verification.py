"""Record an explicit owner confirmation locally. The caller handles the remote lease."""
import argparse
import os
from pathlib import Path
import re
import subprocess


def git(*args, data=None, env=None):
    return subprocess.run(["git", *args], input=data, text=True, stdout=subprocess.PIPE,
                          check=True, env=env).stdout.rstrip("\n")


def require(condition, why):
    if not condition:
        raise SystemExit(why)


def commit(parent, source, message, side_parents):
    author, email, date = git("show", "-s", "--format=%an%x00%ae%x00%aI", source).split("\0")
    env = dict(os.environ, GIT_AUTHOR_NAME=author, GIT_AUTHOR_EMAIL=email, GIT_AUTHOR_DATE=date)
    # Only the first parent can change. Reuse the exact upstream IDs, including
    # for a merge after the tested snapshot. Never replay the side branch.
    parents = [arg for sha in (parent, *side_parents) for arg in ("-p", sha)]
    return git("commit-tree", source + "^{tree}", *parents, data=message + "\n", env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tested", help="exact tested commit on dev")
    parser.add_argument("version", help="VersionName from the tested app.conf")
    parser.add_argument("--title", help="summary for the final group of local changes")
    parser.add_argument("--apply", action="store_true", help="update local dev and main after backup")
    args = parser.parse_args()
    require(git("branch", "--show-current") == "dev", "Switch to dev first.")
    require(not git("status", "--porcelain"), "Working tree is not clean.")
    require("branch refs/heads/main" not in git("worktree", "list", "--porcelain").splitlines(),
            "main is checked out in another worktree.")
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "rebase-merge", "rebase-apply", "REVERT_HEAD"):
        require(not Path(git("rev-parse", "--git-path", marker)).exists(), "Finish the current Git operation first.")
    stable = git("rev-parse", "refs/heads/main")
    dev = git("rev-parse", "refs/heads/dev")
    tested = git("rev-parse", "--verify", "--end-of-options", args.tested + "^{commit}")
    chain = git("log", "--first-parent", "--reverse", "--format=%H %P", stable + ".." + dev).splitlines()
    previous = stable
    parents = {}
    for line in chain:
        sha, *ids = line.split()
        require(ids and ids[0] == previous, "main must be on the first-parent history of dev.")
        parents[sha] = ids
        previous = sha
    commits = list(parents)
    require(tested in parents, "Select a dev first-parent commit after main.")
    config = git("show", tested + ":app/app.conf")
    version = re.search(r"(?m)^VersionName\s*=\s*(\S+)\s*$", config)
    require(version and version[1] == args.version, "VersionName does not match the tested commit.")

    # Never squash across a merge. Also preserve the pre-migration XL snapshot
    # if it is still awaiting owner verification.
    groups = []
    for sha in commits:
        body = git("show", "-s", "--format=%B", sha)
        legacy = re.search(r"(?m)^Upstream-Commit: [0-9a-f]{40}$", body)
        upstream = len(parents[sha]) > 1 or legacy is not None
        if groups and not upstream and not groups[-1][2]:
            groups.pop()
        groups.append((sha, body, upstream))
        if sha == tested:
            break
    parent = stable
    for sha, body, upstream in groups:
        if sha == tested:
            if args.title and not upstream:
                body = args.title
            body += f"\n\n车主确认 {args.version} 实车验证通过。\n\nVehicle-Verified: {args.version}\nTested-Commit: {tested}"
        if sha != tested and parents[sha][0] == parent:
            parent = sha
        else:
            parent = commit(parent, sha, body, parents[sha][1:])
    new_main = parent
    for sha in commits[commits.index(tested) + 1:]:
        parent = commit(parent, sha, git("show", "-s", "--format=%B", sha), parents[sha][1:])
    for name, orig, new in (("main", tested, new_main), ("dev", dev, parent)):
        require(git("rev-parse", orig + "^{tree}") == git("rev-parse", new + "^{tree}"), "Tree mismatch")
        print(name, new, git("show", "-s", "--format=%s", new))
    if not args.apply:
        print("Preview only. No branches changed.")
        return
    backup = Path(git("rev-parse", "--git-common-dir")) / "verification-backups"
    backup.mkdir(exist_ok=True)
    bundle = backup / (dev + ".bundle")
    if not bundle.exists():
        git("bundle", "create", str(bundle), "refs/heads/main", "refs/heads/dev")
    git("bundle", "verify", str(bundle))
    refs = {line.split()[1]: line.split()[0] for line in git("bundle", "list-heads", str(bundle)).splitlines()}
    require(refs.get("refs/heads/main") == stable and refs.get("refs/heads/dev") == dev, "Backup mismatch")
    git("update-ref", "-m", "vehicle verified " + args.version, "--stdin",
        data=f"update refs/heads/main {new_main} {stable}\nupdate refs/heads/dev {parent} {dev}\n")
    print("Local backup", bundle)


if __name__ == "__main__":
    main()
