import pathlib, shutil, subprocess, sys, tempfile
src = pathlib.Path.cwd()
work = pathlib.Path(tempfile.mkdtemp())
M = {
 'no-generation-check': ('bot/db.py', 'if current_generation != expected_watch_generation:', 'if False:'),
 'no-bump-delete_conversation': ('bot/db.py', '            self._bump_watch_generation_nocommit(conversation_id, now)\n            outbox_discarded', '            outbox_discarded'),
 'no-bump-remove_if_seq': ('bot/db.py', '            self._bump_watch_generation_nocommit(conversation_id, now)\n            conn.commit()\n            return True\n        except Exception:\n            conn.rollback()\n            raise\n\n    # ----', '            conn.commit()\n            return True\n        except Exception:\n            conn.rollback()\n            raise\n\n    # ----'),
 'no-bump-remove_completing': ('bot/db.py', '        self._bump_watch_generation_nocommit(conversation_id, now)\n        return True\n\n    def remove_watched_if_seq', '        return True\n\n    def remove_watched_if_seq'),
 'two-reads-snapshot': ('bot/handlers.py', 'initial_watch, initial_watch_generation = db.get_watch_snapshot(conversation_id)', 'initial_watch = db.get_watched(conversation_id); initial_watch_generation = db.get_watch_generation(conversation_id)'),
}
for name,(f,a,b) in [(k,M[k]) for k in (sys.argv[1:] or M)]:
    d = work / name; shutil.copytree(src, d, dirs_exist_ok=True)
    p = d/f; t = p.read_text(); n = t.count(a)
    if n != 1: print(name, 'pattern count', n); continue
    p.write_text(t.replace(a,b))
    r = subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests'], cwd=d, capture_output=True, text=True, env={'PATH':'/usr/bin:/bin','HOME':'/tmp'})
    fails = [l.split(' - ')[0] for l in r.stdout.splitlines() if l.startswith('FAILED')]
    print(name, 'exit', r.returncode, len(fails), 'failed', fails[:6], flush=True)
