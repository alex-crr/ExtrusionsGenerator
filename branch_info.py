"""Detect the current git branch from .git/HEAD without subprocess overhead."""
import os


def read_git_branch(start_dir, max_levels=3):
    """Walk up from start_dir looking for .git and return branch name or ''."""
    cur = os.path.abspath(start_dir)
    for _ in range(max_levels + 1):
        git_path = os.path.join(cur, '.git')
        head_path = None
        if os.path.isdir(git_path):
            head_path = os.path.join(git_path, 'HEAD')
        elif os.path.isfile(git_path):
            try:
                with open(git_path, 'r', encoding='utf-8') as f:
                    first = f.readline().strip()
                if first.startswith('gitdir:'):
                    gdir = first[7:].strip()
                    if not os.path.isabs(gdir):
                        gdir = os.path.join(cur, gdir)
                    head_path = os.path.join(gdir, 'HEAD')
            except OSError:
                return ''
        if head_path and os.path.isfile(head_path):
            try:
                with open(head_path, 'r', encoding='utf-8') as f:
                    head = f.readline().strip()
            except OSError:
                return ''
            prefix = 'ref: refs/heads/'
            if head.startswith(prefix):
                return head[len(prefix):]
            if head:
                return head[:7]
            return ''
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return ''


def dev_branch(start_dir):
    """Return branch name if non-production (not '', 'main', or 'master')."""
    b = read_git_branch(start_dir)
    if b in ('', 'main', 'master'):
        return ''
    return b


def label(base, start_dir):
    """Return 'base [branch]' on a dev branch, or 'base' on main/master/bundle."""
    b = dev_branch(start_dir)
    return f'{base} [{b}]' if b else base


def id_suffix(start_dir):
    """Return sanitized '_<branch>' suffix for command/palette IDs, or ''."""
    b = dev_branch(start_dir)
    if not b:
        return ''
    out = []
    prev_us = False
    for ch in b:
        if ch.isalnum() or ch == '_':
            out.append(ch)
            prev_us = (ch == '_')
        elif not prev_us:
            out.append('_')
            prev_us = True
    slug = ''.join(out).strip('_')
    return f'_{slug}' if slug else ''


def scoped_id(base_id, start_dir):
    """Return base_id + id_suffix(start_dir)."""
    return base_id + id_suffix(start_dir)
