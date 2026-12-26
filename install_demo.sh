#!/usr/bin/env bash
# Call from a separate v16 development bench with an empty .localhost site.
set -euo pipefail
site=${1:-care.localhost}
src=$(cd "$(dirname "$0")" && pwd -P)
[[ "$site" =~ ^[a-zA-Z0-9-]+\.localhost$ ]] || { echo "Choose a .localhost demo site."; exit 1; }
[[ -x env/bin/python && -f "sites/$site/site_config.json" && -f sites/apps.txt ]] || {
  echo "Start in the development bench containing $site."; exit 1;
}
env/bin/python - <<'PY'
import frappe, erpnext, hrms
for package in (frappe, erpnext, hrms):
    print(package.__name__,package.__version__)
    if not package.__version__.startswith("16."):
        raise SystemExit("This installer requires a separate v16 development bench.")
PY
apps=$(bench --site "$site" list-apps)
for name in frappe erpnext hrms; do
  grep -Eq "^$name[[:space:]]" <<<"$apps" || { echo "Install $name on the demo site first."; exit 1; }
done
if [[ ! -d apps/care_module ]]; then
  [[ "$(basename "$src")" == care_module && "$src" != *" "* ]] || {
    echo "Extract to a directory named care_module in a path without spaces."; exit 1;
  }
  if [[ ! -d "$src/.git" ]]; then
    git -C "$src" init -q -b main
    git -C "$src" add -- care_module pyproject.toml README.md license.txt .gitignore install_demo.sh
    git -C "$src" -c user.name="Care Module" -c user.email="demo@example.com" commit -qm "Import Care Module demo"
  fi
  bench get-app "$src"
elif [[ "$(cd apps/care_module && pwd -P)" != "$src" ]]; then
  echo "A different care_module checkout is already present. No files replaced."; exit 1
fi
if ! grep -Eq '^care_module[[:space:]]' <<<"$apps"; then
  bench --site "$site" install-app care_module
fi
bench build --app care_module
bench --site "$site" migrate
bench --site "$site" set-config -p care_demo 1
bench --site "$site" execute care_module.demo.seed
bench --site "$site" execute care_module.acceptance.run
bench --site "$site" execute care_module.permission_checks.run
bench --site "$site" list-apps
