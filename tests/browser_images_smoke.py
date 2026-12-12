"""Usage: python -B tests/browser_images_smoke.py PANEL_IMAGE (Playwright + Chrome)."""
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from browser_hf_smoke import ROOT, docker
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(ROOT / 'panel' / 'tests'))
from fixturetree import Reg, image


def check(page, url):
    page.goto(url + '/auth/dev-login?user=tester&groups=admins')
    row = lambda key: page.locator(f'.col:not(.gone) .row[data-key="{key}"]')
    expect(row('containers')).to_contain_text('Images')
    expect(row('local')).to_have_count(0)
    expect(page.locator('.ccard[data-open="containers"]')).to_contain_text('2 repositories')
    expect(page.locator('.ccard[data-open="local"]')).to_have_count(0)
    row('containers').click()
    expect(row('local')).to_have_count(1)
    row('local').click()
    expect(page.locator('#detail')).to_contain_text('Deletion is permanent')
    row('local/sample').click()
    pull = 'docker pull local.example.test:5001/local/sample:1'
    expect(page.locator(f'#detail [data-copy="{pull}"]')).to_be_visible()
    expect(page.locator('#detail [data-copy="docker push local.example.test:5001/local/sample:1"]')).to_have_count(1)
    page.locator('#detail [data-goto="1"]').click()
    expect(page.locator('#crumbs')).to_contain_text('Local images')
    expect(page).to_have_url(url + '/tree/local/local%2Fsample/1')
    page.reload()
    expect(page.locator(f'#detail [data-copy="{pull}"]')).to_be_visible()
    row('containers').click()
    row('docker.io').click()
    row('library/sample').click()
    expect(page.locator('#detail [data-copy="docker pull mirror.example.test:5000/library/sample:1"]')).to_be_visible()
    page.locator('#search-btn').click()
    page.locator('#cmdk input').fill('local/sample')
    page.locator('#cmdk .hit').filter(has_text='local/sample').first.click()
    expect(page.locator(f'#detail [data-copy="{pull}"]')).to_be_visible()
    expect(page.locator('#crumbs')).to_contain_text('Local images')
    page.goto(url + '/setup/local/push')
    expect(page.locator('#detail [data-copy="docker push local.example.test:5001/local/example:1"]')).to_be_visible()
    expect(page.locator('#crumbs')).to_contain_text('Images')


def run(tmp, panel_image):
    for key, repo in [('docker.io', 'library/sample'), ('local', 'local/sample')]:
        reg = Reg(tmp / 'registry' / key)
        digest, _ = image(reg, [b'sample'], [])
        reg.tag(repo, '1', digest)
    name = 'cachemire-images-' + uuid4().hex[:12]
    docker('run', '-d', '--name', name, '-p', '127.0.0.1::8097', '-e', 'PANEL_DEV=true',
           '-e', 'PANEL_DEV_CONTAINER=true', '-e', 'PANEL_HOST=0.0.0.0', '-e', 'PANEL_NO_HEALTH=true',
           '-e', 'PANEL_PUBLIC_LOCAL_REGISTRY_HOST=local.example.test:5001',
           '-e', 'PANEL_PUBLIC_REGISTRY_HOST=mirror.example.test:5000', '-v', f'{tmp}:/cache:ro',
           '-v', f'{ROOT}/panel/app:/srv/app:ro', '-v', f'{ROOT}/panel/web:/srv/web:ro', panel_image)
    try:
        url = 'http://' + docker('port', name, '8097/tcp')
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome')
            page = browser.new_page(reduced_motion='reduce')
            for _ in range(100):
                try:
                    if page.request.get(url + '/api/me').status == 401:
                        break
                except Exception:
                    pass
                time.sleep(.1)
            check(page, url)
            browser.close()
    finally:
        docker('rm', '-fv', name)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp), sys.argv[1])
    print('Images navigation, counts, search, deep link and copy targets passed')
