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


def commit(parent, source, message):
    author, email, date = git("show", "-s", "--format=%an%x00%ae%x00%aI", source).split("\0")
    env = dict(os.environ, GIT_AUTHOR_NAME=author, GIT_AUTHOR_EMAIL=email, GIT_AUTHOR_DATE=date)
    return git("commit-tree", source + "^{tree}", "-p", parent, data=message + "\n", env=env)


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
    chain = git("rev-list", "--reverse", "--parents", stable + ".." + dev).splitlines()
    previous = stable
    commits = []
    for line in chain:
        sha, *parents = line.split()
        require(parents == [previous], "Expected a linear dev branch extending main.")
        commits.append(sha)
        previous = sha
    require(tested in commits, "The tested commit must be on dev after main.")
    config = git("show", tested + ":app/app.conf")
    version = re.search(r"(?m)^VersionName\s*=\s*(\S+)\s*$", config)
    require(version and version[1] == args.version, "VersionName does not match the tested commit.")

    # Upstream snapshots stay separate. Never include later work in the verified tree.
    groups = []
    for sha in commits:
        body = git("show", "-s", "--format=%B", sha)
        upstream = bool(re.search(r"(?m)^Upstream-Commit: [0-9a-f]{40}$", body))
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
        if sha != tested and git("rev-parse", sha + "^") == parent:
            parent = sha
        else:
            parent = commit(parent, sha, body)
    new_main = parent
    for sha in commits[commits.index(tested) + 1:]:
        parent = commit(parent, sha, git("show", "-s", "--format=%B", sha))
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
