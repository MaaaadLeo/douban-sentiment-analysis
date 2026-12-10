"""Independent, ephemeral Chrome session. No user profile, saved reviews or visible tabs."""
from playwright.sync_api import sync_playwright, Error
from urllib.parse import urlsplit
import sys, shutil, re

def collect(subject):
    if not re.fullmatch('[0-9]{1,12}',subject):
        raise ValueError('无效条目')
    root=f'https://movie.douban.com/subject/{subject}/'
    with sync_playwright() as engine:
        opts={'channel':'chrome'} if sys.platform=='darwin' else {'executable_path':shutil.which('chromium')}
        browser=engine.chromium.launch(headless=True,**opts)
        try:
            page=browser.new_page(locale='zh-CN')
            page.route('**/*',lambda route:route.abort() if route.request.resource_type in ('image','media','font') else route.continue_())
            def visit(url,selector):
                response=page.goto(url,wait_until='domcontentloaded',timeout=22000)
                if not response or response.status>=400:
                    raise ValueError('豆瓣页面暂不可用')
                page.locator(selector).first.wait_for(state='attached',timeout=9000)
                actual=urlsplit(page.url)
                if actual.hostname!='movie.douban.com' or actual.path.rstrip('/')!=urlsplit(url).path.rstrip('/'):
                    raise ValueError('豆瓣要求验证或条目发生跳转')
            visit(root,'[property="v:itemreviewed"]')
            title=page.locator('[property="v:itemreviewed"]').first.inner_text().strip()
            score=''.join(page.locator('[property="v:average"]').all_text_contents()).strip()
            rating=float(score) if re.fullmatch(r'\d+(?:\.\d+)?',score) and 0<float(score)<=10 else None
            reviews={}
            warnings=[]
            for start in range(0,200,20):
                try:
                    visit(root+f'comments?status=P&start={start}&limit=20&sort=new_score','#comments,.comment-item')
                    old=len(reviews)
                    for text in page.locator('.comment-item .short').all_text_contents():
                        text=' '.join(text.split())
                        if text: reviews[text]=None
                        if len(reviews)==100:break
                    if len(reviews) in (100,old):break
                except (Error,ValueError):
                    warnings.append('后续短评不可用或需要验证。')
                    break
            if len(reviews)<100:warnings.append('未取得全部目标短评。')
            return title,rating,list(reviews),warnings
        finally:
            browser.close()
