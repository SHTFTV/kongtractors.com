#!/usr/bin/env python3
"""Bounded Kong writer. Official-source discovery and reviewed briefs -> verified pages.
No paid services, secrets, unreviewed feeds, or unrestricted crawl. A discovered
candidate is checked for source, model, paid-placement signals, media and dedupe before release.
"""
import argparse, copy, datetime as dt, email.utils, hashlib, html, json, os, re, shutil, struct, subprocess, sys
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit, urlunsplit
from html.parser import HTMLParser

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from research import build_cover,discover_and_draft,model_from,stable_source_digest
PACIFIC=ZoneInfo('America/Los_Angeles')
STATE='operations/publisher-state.json'
FIXED={'index.html','blog/index.html','feed.xml','sitemap.xml','vercel.json',STATE,'operations/branded-media.json'}
SPONSOR=re.compile(r'\b(?:sponsored|advertorial|paid (?:partnership|promotion|placement|content))\b',re.I)
class Rejected(Exception): pass
class Visible(HTMLParser):
    def __init__(self): super().__init__(); self.skip=0; self.parts=[]
    def handle_starttag(self,t,a):
        if t in ('script','style','noscript'): self.skip+=1
    def handle_endtag(self,t):
        if t in ('script','style','noscript') and self.skip: self.skip-=1
    def handle_data(self,s):
        if not self.skip:self.parts.append(s)
def visible(raw):
    p=Visible();p.feed(raw.decode('utf-8',errors='replace'));return ' '.join(p.parts)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def stable(obj):return digest(json.dumps(obj,sort_keys=True,separators=(',',':')).encode())
def canonical(u):
    p=urlsplit(u)
    if p.scheme!='https' or p.username or p.password or p.port not in (None,443):raise Rejected('SOURCE_URL_NOT_HTTPS')
    return urlunsplit(('https',p.netloc.lower(),p.path or '/',p.query,''))
def get(u):
    # Reviewed exact public URLs only. Follow HTTPS redirects, no local/file URLs.
    r=subprocess.run(['curl','--fail','--silent','--show-error','--location','--proto','=https','--proto-redir','=https','--connect-timeout','10','--max-time','40','--retry','1','--retry-delay','2','--max-filesize','25000000',u],capture_output=True)
    if r.returncode:raise Rejected('SOURCE_FETCH_FAILED:'+str(r.returncode)+':'+u)
    return r.stdout

def jpg_dimensions(raw):
    if raw[:2]!=b'\xff\xd8':raise Rejected('FEATURED_IMAGE_NOT_JPEG')
    i=2
    while i<len(raw):
        if raw[i]!=255:i+=1;continue
        while raw[i]==255:i+=1
        marker=raw[i];i+=1
        if marker in (0xd8,0xd9):continue
        n=int.from_bytes(raw[i:i+2],'big')
        if marker in (0xc0,0xc1,0xc2):
            h,w=struct.unpack('>HH',raw[i+3:i+7]);return w,h
        i+=n
    raise Rejected('IMAGE_DIMENSIONS_UNREADABLE')

def check_runtime(root,policy,fetch):
    if policy['repository']!='SHTFTV/kongtractors.com' or policy['branch']!='main' or policy['domain']!='https://kongtractors.com':raise Rejected('WRONG_RESOURCE_BINDING')
    if os.getenv('GITHUB_ACTIONS')=='true':
        if os.getenv('GITHUB_REPOSITORY')!=policy['repository'] or os.getenv('GITHUB_REF')!='refs/heads/main':raise Rejected('WRONG_RUNTIME_REPOSITORY_OR_BRANCH')
    for path,expected in policy['codeManifest'].items():
        if digest((root/path).read_bytes())!=expected:raise Rejected('CODE_MANIFEST_CHANGED:'+path)
    sot=(root/'operations/KONGTRACTORS-SOT.md').read_bytes()
    if digest(sot)!=policy['siteSotSha256']:raise Rejected('SITE_SOT_CHANGED')
    register=json.loads(fetch(policy['sharedPreflight']['url']))
    if stable(register)!=policy['sharedPreflight']['canonicalJsonSha256'] or register['version']!=policy['sharedPreflight']['version']:raise Rejected('SHARED_PREFLIGHT_CHANGED_REVIEW_REQUIRED')
    # Existing held actions remain held. This workflow neither installs the
    # private policy bundle nor performs shared-v3 or secret changes.
    for case in register.get('cases',[]):
        if case.get('site')=='kongtractors.com' and case.get('operation') in ('unattended_repository_write','production_content_release') and case.get('state')=='rejected-held':raise Rejected('EXACT_KONG_ACTION_HELD:'+case['id'])
    return {'siteSotSha256':digest(sot),'sharedPreflightVersion':register['version'],'sharedPreflightDigest':stable(register),'codeManifestDigest':stable(policy['codeManifest'])}

def check_article_quality(b,policy,now):
    # Preserve the historical publication rules for dated replays.
    if now.astimezone(PACIFIC).date().isoformat() < policy['longFormFrom']:
        return
    plain=html.unescape(re.sub(r'<[^>]*>', ' ', b.get('bodyHtml','')))
    words=sum(1 for word in plain.split() if any(ch.isalnum() for ch in word))
    if words < policy['minimumBodyWords']:
        raise Rejected(f'EXPAND_ARTICLE_BEFORE_PUBLICATION: {words} words, minimum {policy["minimumBodyWords"]}')
    pairs=b.get('faqs')
    if not isinstance(pairs,list) or not pairs or not all(isinstance(pair,list) and len(pair)==2 and all(isinstance(t,str) and t.strip() for t in pair) for pair in pairs):
        raise Rejected('ADD_VISIBLE_FAQS_BEFORE_PUBLICATION')

def validate_brief(root,b,policy,fetch,now):
    slug=b.get('slug','')
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+){2,100}',slug):raise Rejected('INVALID_SLUG')
    mode=b.get('publicationMode','reviewed')
    if mode=='autonomous-researched':
        research=b.get('research',{})
        if research.get('status')!='checks-passed' or research.get('pipeline')!='bounded-official-page-v1':raise Rejected('AUTONOMOUS_RESEARCH_RECORD_INCOMPLETE')
        researched=dt.datetime.fromisoformat(research['researchedAt'])
        if researched.tzinfo is None or researched>now or (now-researched).total_seconds()>6*60*60:raise Rejected('AUTONOMOUS_RESEARCH_STALE')
        if not policy.get('imagePolicy',{}).get('ownerAuthorized'):raise Rejected('AUTOMATIC_IMAGE_USE_NOT_AUTHORIZED')
        if b.get('review',{}).get('paidPromotion'):raise Rejected('EXCLUDED_PAID_PROMOTION')
    elif mode=='reviewed':
        review=b.get('review',{})
        if review.get('paidPromotion') or review.get('state') in ('sponsored','excluded-paid'):raise Rejected('EXCLUDED_PAID_PROMOTION')
        if review.get('state')!='reviewed' or not review.get('factsAndLimitsChecked') or review.get('desktopPhoneVisualCheck')!='passed':raise Rejected('EDITORIAL_REVIEW_INCOMPLETE')
        reviewed=dt.datetime.fromisoformat(review['reviewedAt'])
        if reviewed.tzinfo is None or reviewed>now or (now-reviewed).days>policy['maxReviewAgeDays']:raise Rejected('STALE_OR_INVALID_REVIEW')
        if len(b.get('bodyHtml',''))<1600:raise Rejected('INVALID_REVIEWED_BODY')
    else:raise Rejected('PUBLICATION_MODE_NOT_ALLOWED')
    if re.search(r'<(?:script|iframe|form|object)\b|\bon\w+\s*=',b['bodyHtml'],re.I):raise Rejected('UNSAFE_EDITORIAL_MARKUP')
    check_article_quality(b,policy,now)
    source=canonical(b['sourceCanonicalUrl'])
    if source not in [s['url'] for s in b['sources']]:raise Rejected('CANONICAL_SOURCE_NOT_REVIEWED')
    seen=set()
    for s in b['sources']:
        u=canonical(s['url'])
        if u in seen:raise Rejected('DUPLICATE_SOURCE')
        seen.add(u)
        if urlsplit(u).hostname not in policy['allowedSourceHosts']:raise Rejected('SOURCE_HOST_NOT_APPROVED')
        data=fetch(u)
        if s['type']=='pdf':
            if not data.startswith(b'%PDF-') or digest(data)!=s['sha256']:raise Rejected('REVIEWED_DOCUMENT_CHANGED:'+u)
        else:
            text=visible(data)
            if SPONSOR.search(text):raise Rejected('EXCLUDED_SOURCE_DISCLOSURE:'+u)
            if not all(term.lower() in text.lower() for term in s.get('requiredText',[])):raise Rejected('REVIEWED_FACT_ANCHOR_MISSING:'+u)
            if mode=='autonomous-researched' and u==source and stable_source_digest(data)!=b['research'].get('sourceSha256'):raise Rejected('AUTONOMOUS_SOURCE_CHANGED_DURING_PREFLIGHT:'+u)
    media=b['media'];path=media['path']
    if not re.fullmatch(r'assets/[a-z0-9-]+\.jpg',path):raise Rejected('INVALID_FEATURED_PATH')
    data=(root/path).read_bytes()
    if jpg_dimensions(data)!=(1600,900) or digest(data)!=media['sha256']:raise Rejected('FEATURED_IMAGE_IDENTITY_CHANGED')
    if mode=='autonomous-researched':
        image_url=canonical(media.get('sourceImageUrl',''))
        if urlsplit(image_url).hostname not in policy.get('allowedImageHosts',[]):raise Rejected('OFFICIAL_IMAGE_HOST_NOT_APPROVED')
        image_data=fetch(image_url)
        if digest(image_data)!=b['research'].get('imageSha256'):raise Rejected('OFFICIAL_IMAGE_CHANGED_DURING_PREFLIGHT')
        if image_url!=b['research'].get('imageUrl'):raise Rejected('OFFICIAL_IMAGE_PROVENANCE_MISMATCH')
        if media.get('sourceUrl')!=source or media.get('rights',{}).get('basis')!=policy.get('imagePolicy',{}).get('authorizationRecord'):raise Rejected('OFFICIAL_IMAGE_ATTRIBUTION_INCOMPLETE')
    return source

def render(root,b,now):
    date=now.astimezone(PACIFIC).isoformat(timespec='seconds');display=now.astimezone(PACIFIC).strftime('%B %d, %Y').replace(' 0',' ')
    url='https://kongtractors.com/blog/'+b['slug']+'.html';im='/'+b['media']['path'];e=html.escape
    schema={'@context':'https://schema.org','@type':'Article','headline':b['title'],'description':b['description'],'datePublished':date,'dateModified':date,'mainEntityOfPage':url,'articleSection':'Compact equipment guides','image':{'@type':'ImageObject','url':'https://kongtractors.com'+im,'width':1600,'height':900,'creditText':b['media'].get('creditText', 'Ditch Witch / The Charles Machine Works, Inc.; Kong editorial panel')},'isBasedOn':[s['url'] for s in b['sources']],'author':{'@type':'Organization','name':'Kong Journal'},'publisher':{'@type':'Organization','name':'Kong Tractors','url':'https://kongtractors.com'}}
    fields={'TITLE':e(b['title']),'DESCRIPTION':e(b['description']),'URL':url,'IMAGE_URL':'https://kongtractors.com'+im,'DATE':date,'SCHEMA':json.dumps(schema).replace('<','\\u003c'),'CATEGORY':e(b['category']),'DECK':e(b['deck']),'DISPLAY_DATE':display,'IMAGE':im,'ALT':e(b['media']['alt']),'CREDIT':b['media']['creditHtml'],'BODY':b['bodyHtml'],'SOURCES':''.join('<li><a href="'+e(s['url'],quote=True)+'">'+e(s['label'])+'</a></li>' for s in b['sources']),'EDITORIAL_NOTE':e(b['editorialNote'])}
    article=(root/'editorial/templates/article.html').read_text()
    if b.get('faqs'):
        pairs=b['faqs']
        fields['BODY']+='<h2>Frequently asked questions</h2>'+''.join('<h3>'+e(q)+'</h3><p>'+e(a)+'</p>' for q,a in pairs)
        faq={'@context':'https://schema.org','@type':'FAQPage','mainEntity':[{'@type':'Question','name':q,'acceptedAnswer':{'@type':'Answer','text':a}} for q,a in pairs]}
        article=article.replace('</head>','<script type="application/ld+json">'+json.dumps(faq).replace('<','\\u003c')+'</script></head>')
    for key,val in fields.items():article=article.replace('@@'+key+'@@',val)
    if '@@' in article:raise Rejected('TEMPLATE_TOKEN_UNRESOLVED')
    card=f'<a class="kj-card" href="/blog/{b["slug"]}.html"><img src="{im}" width="1600" height="900" loading="lazy" alt="{e(b["media"]["alt"],quote=True)}" style="aspect-ratio:16/9;object-fit:contain;background:#101110"><div><p class="k-kicker">COMPACT EQUIPMENT / ACCESS GUIDE</p><time datetime="{date}">{display}</time><h3>{e(b["title"])}</h3><p>{e(b["description"])}</p><span>READ THE GUIDE ↗</span></div></a>'
    outputs={'blog/'+b['slug']+'.html':article}
    for path in ['index.html','blog/index.html']:
        text=(root/path).read_text()
        if text.count('<div class="kj-cards">')!=1:raise Rejected('ARCHIVE_INSERTION_TARGET_CHANGED:'+path)
        text=text.replace('<div class="kj-cards">','<div class="kj-cards">'+card,1)
        if path=='index.html':text=re.sub(r'Latest article: <time.*?</time>',f'Latest article: <time datetime="{date}">{display}</time>',text)
        outputs[path]=text
    feed=(root/'feed.xml').read_text();item=f'<item><title>{e(b["title"])}</title><link>{url}</link><guid>{url}</guid><pubDate>{email.utils.format_datetime(now.astimezone(PACIFIC))}</pubDate><description>{e(b["description"])}</description></item>'
    if '<item>' not in feed:raise Rejected('FEED_INSERTION_TARGET_CHANGED')
    outputs['feed.xml']=feed.replace('<item>',item+'<item>',1)
    outputs['sitemap.xml']=(root/'sitemap.xml').read_text().replace('</urlset>',f'<url><loc>{url}</loc><lastmod>{now.astimezone(PACIFIC).date()}</lastmod></url></urlset>')
    conf=json.loads((root/'vercel.json').read_text());conf['redirects'] += [{'source':'/blog/'+b['slug']+suffix,'destination':'/blog/'+b['slug']+'.html','permanent':True} for suffix in ['', '/']];outputs['vercel.json']=json.dumps(conf,indent=2)+'\n'
    import xml.etree.ElementTree as ET
    for path in ['feed.xml','sitemap.xml']:ET.fromstring(outputs[path])
    return outputs,{'id':b['id'],'slug':b['slug'],'url':url,'title':b['title'],'datePublished':date,'model':b['model'],'useCase':b['useCase'],'sourceCanonicalUrl':b['sourceCanonicalUrl'],'sourceDedupeKey':digest(b['sourceCanonicalUrl'].encode()),'featuredImage':'https://kongtractors.com'+im,'featuredImageSha256':b['media']['sha256'],'publicationMode':b.get('publicationMode','reviewed'),'brand':b.get('brand'),'status':'written-awaiting-live-verification'}

def repair_published_images(root,policy,state,fetch,now):
    outputs={};repaired=[]
    specs=policy.get('imageRepairs',[])
    if not specs:return outputs,repaired
    ledger_path=root/'operations/branded-media.json';ledger=json.loads(ledger_path.read_text())
    for spec in specs:
        slug=spec['slug']
        if not re.fullmatch(r'[a-z0-9-]+',slug):raise Rejected('IMAGE_REPAIR_SLUG_NOT_ALLOWED')
        article_path='blog/'+slug+'.html';asset_path='assets/kong-auto-'+slug+'.jpg'
        pub=next((x for x in state.get('published',[]) if x.get('slug')==slug),None)
        record=next((x for x in ledger.get('records',[]) if x.get('article')=='/'+article_path),None)
        if not pub or not record:continue
        article=(root/article_path).read_text();current_url=pub.get('featuredImage','');current_rel=current_url.removeprefix('https://kongtractors.com')
        bindings_ok=all(mark in article for mark in (f'<meta property=\"og:image\" content=\"{current_url}\">',f'<meta name=\"twitter:image\" content=\"{current_url}\">',f'\"url\": \"{current_url}\"',f'src=\"{current_rel}\"'))
        for card_path in ('index.html','blog/index.html'):
            page=(root/card_path).read_text() if (root/card_path).exists() else ''
            bindings_ok=bindings_ok and current_rel in page
        if record.get('sourceImage')==spec['sourceImageUrl'] and pub.get('featuredImageSha256')==record.get('assetSha256') and bindings_ok:continue
        product_url=canonical(spec['productSourceUrl']);image_url=canonical(spec['sourceImageUrl'])
        if urlsplit(product_url).hostname not in policy['allowedSourceHosts']:raise Rejected('IMAGE_REPAIR_SOURCE_HOST_NOT_APPROVED')
        if urlsplit(image_url).hostname not in policy.get('allowedImageHosts',[]):raise Rejected('IMAGE_REPAIR_HOST_NOT_APPROVED')
        raw=fetch(image_url)
        media=build_cover(root,slug,spec['model'],raw,image_url,product_url,policy['imagePolicy']['authorizationRecord'])
        credit=f"Manufacturer image from the <a href=\"{html.escape(product_url,quote=True)}\">official {html.escape(spec['model'])} product page</a>; Kong added an editorial title panel."
        revision=media['sha256'][:12];relative_url='/'+asset_path+'?v='+revision;featured_url='https://kongtractors.com'+relative_url
        figure=f'<figure><img class="lx-cover" src="{relative_url}" width="1600" height="900" alt="{html.escape(spec["alt"],quote=True)}" fetchpriority="high"><figcaption>{credit}</figcaption></figure>'
        base_absolute='https://kongtractors.com/'+asset_path;base_relative='/'+asset_path
        pattern=re.compile(r'(?:'+re.escape(base_absolute)+'|'+re.escape(base_relative)+r')(?:\?v=[0-9a-f]+)*')
        def replace_featured_urls(text):
            return pattern.sub(lambda match:featured_url if match.group(0).startswith(base_absolute) else relative_url,text)
        article=replace_featured_urls(article)
        updated,n=re.subn(r'<figure><img class="lx-cover"[^>]*>.*?</figure>',lambda _:figure,article,count=1)
        if n!=1:
            (root/media['path']).unlink(missing_ok=True);raise Rejected('IMAGE_REPAIR_HERO_FIGURE_NOT_UNIQUE')
        image_data=(root/media['path']).read_bytes()
        outputs[article_path]=updated;outputs[media['path']]=image_data
        for site_path in ('index.html','blog/index.html'):
            page=(root/site_path).read_text();changed=replace_featured_urls(page)
            if changed!=page:outputs[site_path]=changed
        record.update(sourceUrl=product_url,sourceImage=image_url,credit=media['creditText'],assetSha256=media['sha256'],treatment='Official Takeuchi product photograph with Kong editorial panel; no product features altered')
        pub['featuredImage']=featured_url;pub['featuredImageSha256']=media['sha256'];pub['status']='written-awaiting-live-verification';pub.pop('verifiedAt',None)
        repaired.append(dict(pub))
    if repaired:outputs['operations/branded-media.json']=json.dumps(ledger,indent=2)+'\n'
    return outputs,repaired

def run(root,fetch=get,now=None,only=None):
    now=now or dt.datetime.now(dt.timezone.utc);policy=json.loads((root/'editorial/publisher-policy.json').read_text());checks=check_runtime(root,policy,fetch)
    state=json.loads((root/STATE).read_text()) if (root/STATE).exists() else {'version':1,'published':[],'blocked':{},'excluded':{}}
    before=copy.deepcopy(state);report={'observedAt':now.isoformat(),'trigger':os.getenv('GITHUB_EVENT_NAME','local-preview'),'repository':policy['repository'],'sourceCommit':os.getenv('GITHUB_SHA'),'loadedPolicy':checks,'published':[],'skipped':[],'blocked':[],'excluded':[],'scope':'Reviewed briefs plus bounded discovery on approved official manufacturer pages; no paid model calls or unrestricted crawling','autonomousResearch':{'status':'not-run'}}
    history='\n'.join(f.read_text() for f in (root/'blog').glob('*.html'))
    prior=json.loads((root/'operations/curator-publications.json').read_text()).get('publishedOrPending',[])
    sources={x.get('sourceCanonicalUrl',x.get('canonicalSourceUrl')) for x in state['published']+prior};models={(x.get('model'),x.get('useCase')) for x in state['published']+prior}
    already_today=any(dt.datetime.fromisoformat(x['datePublished']).astimezone(PACIFIC).date()==now.astimezone(PACIFIC).date() for x in state['published'])
    outputs={}
    repair_outputs,repair_publications=repair_published_images(root,policy,state,fetch,now);outputs.update(repair_outputs);report['published'].extend(repair_publications)
    for path in sorted((root/'editorial/briefs').glob('*.json')):
        b=json.loads(path.read_text());key=b.get('id',path.stem)
        if only and key!=only:continue
        if key in state['excluded']:
            report['skipped'].append({'id':key,'reason':'durably-excluded'});continue
        if b.get('sourceCanonicalUrl') in sources or (b.get('model'),b.get('useCase')) in models or ('/blog/'+b.get('slug','')+'.html') in history:
            report['skipped'].append({'id':key,'reason':'already-published'});continue
        if dt.datetime.fromisoformat(b['notBefore'])>now:
            report['skipped'].append({'id':key,'reason':'not-due'});continue
        if already_today:
            report['skipped'].append({'id':key,'reason':'one-new-article-per-Pacific-day'});continue
        blocked=state['blocked'].get(key)
        if blocked and dt.datetime.fromisoformat(blocked['nextAttempt'])>now:
            report['skipped'].append({'id':key,'reason':'blocked-backoff','blocker':blocked['reason']});continue
        try:
            validate_brief(root,b,policy,fetch,now)
            candidate,pub=render(root,b,now)
        except (Rejected,ValueError,KeyError,OSError) as exc:
            reason=str(exc)
            if reason.startswith('EXCLUDED_'):
                row={'id':key,'sourceCanonicalUrl':b.get('sourceCanonicalUrl'),'reason':reason,'excludedAt':now.isoformat()};state['excluded'][key]=row;state['blocked'].pop(key,None);report['excluded'].append(row)
            else:
                row={'id':key,'reason':reason,'observedAt':now.isoformat(),'nextAttempt':(now+dt.timedelta(hours=6)).isoformat()};state['blocked'][key]=row;report['blocked'].append(row)
            continue
        if any(path not in FIXED and path!='blog/'+b['slug']+'.html' for path in candidate):raise Rejected('OUTPUT_PATH_OUTSIDE_CONTRACT')
        outputs.update(candidate);state['published'].append(pub);state['blocked'].pop(key,None);report['published'].append(pub);already_today=True
    if not already_today and not only and not report['published']:
        drafted,research_report=discover_and_draft(root,policy,fetch,now,sources,{(model_from(str(value)) or str(value).upper().replace(' ','')).upper() for x in state['published']+prior for value in [x.get('model'),*(x.get('relatedModels') or [])] if value},state)
        report['autonomousResearch']=research_report
        report['blocked'].extend(research_report.get('blocked',[]));report['excluded'].extend(research_report.get('excluded',[]))
        if drafted:
            try:
                validate_brief(root,drafted,policy,fetch,now)
                candidate_outputs,pub=render(root,drafted,now)
                media_path=drafted['media']['path']
                candidate_outputs[media_path]=(root/media_path).read_bytes()
                if any(path not in FIXED and path not in ('blog/'+drafted['slug']+'.html',media_path) for path in candidate_outputs):raise Rejected('OUTPUT_PATH_OUTSIDE_CONTRACT')
                outputs.update(candidate_outputs);state['published'].append(pub);state['blocked'].pop(drafted['id'],None);report['published'].append(pub)
                ledger=json.loads((root/'operations/branded-media.json').read_text());ledger.setdefault('records',[]).append({'article':'/blog/'+drafted['slug']+'.html','asset':'/'+media_path,'brand':drafted.get('brand','manufacturer'),'watermark':'Kong gorilla mark and KONGTRACTORS.COM title band','style':'Owner-authorized black/red/white official-manufacturer editorial cover','sourceUrl':drafted['sourceCanonicalUrl'],'sourceImage':drafted['media']['sourceImageUrl'],'credit':drafted['media']['creditText'],'treatment':'Official manufacturer source image with Kong editorial panel; no product features altered','rights':drafted['media']['rights'],'assetSha256':drafted['media']['sha256'],'datePolicy':'Publication date set only after live verification','slots':['homepage-card','article-hero','og:image','twitter:image','article-schema']})
                outputs['operations/branded-media.json']=json.dumps(ledger,indent=2)+'\n';already_today=True
            except (Rejected,ValueError,KeyError,OSError) as exc:
                (root/drafted['media']['path']).unlink(missing_ok=True)
                reason=str(exc);row={'id':drafted['id'],'reason':reason,'observedAt':now.isoformat(),'nextAttempt':(now+dt.timedelta(hours=6)).isoformat()}
                state.setdefault('blocked',{})[drafted['id']]=row;report['blocked'].append(row)
    if state!=before:outputs[STATE]=json.dumps(state,indent=2)+'\n'
    # All candidate files are built and validated before touching the checkout.
    for path,content in outputs.items():
        dest=root/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(content) if isinstance(content,bytes) else dest.write_text(content)
    report['changedPaths']=sorted(outputs);report['remainingBlockers']=list(state['blocked'].values());report['pendingLive']=[x for x in state['published'] if x['status']=='written-awaiting-live-verification'];report['status']='article-written' if report.get('published') else ('blocked-items-retained' if report.get('remainingBlockers') else ('idle-no-eligible-official-source' if report.get('autonomousResearch',{}).get('status')!='not-run' else 'idle-no-reviewed-new-briefs'));return report

def commit_and_push(root,report):
    paths=report['changedPaths']
    if not paths:return None
    git=lambda *a:subprocess.check_output(['git','-C',str(root),*a],text=True).strip()
    base=git('rev-parse','HEAD');git('fetch','origin','main')
    if git('rev-parse','origin/main')!=base:raise Rejected('MAIN_CHANGED_NO_FORCE_PUSH_RETRY_NEXT_RUN')
    dirty=set(subprocess.check_output(['git','-C',str(root),'status','--porcelain'],text=True).splitlines())
    expected=set(paths)
    for row in dirty:
        path=row[3:]
        if path not in expected:raise Rejected('UNEXPECTED_WORKTREE_CHANGE:'+path)
    git('config','user.name','Kong Publisher')
    git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
    git('add','--',*paths);git('diff','--cached','--check')
    git('commit','-m','Record verified Kong article publication' if report.get('liveEvidence') else ('Publish autonomous source-verified Kong guide' if any(x.get('publicationMode')=='autonomous-researched' for x in report.get('published',[])) else ('Publish reviewed Kong equipment guide' if report['published'] else 'Record Kong publisher blocked or excluded item')))
    # The ephemeral native job token is restricted to this repository. It is
    # never saved in git config, source, artifacts or deployment environment.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        ask=Path(tmp)/'askpass.sh';ask.write_text('#!/bin/sh\ncase "$1" in *Username*) printf "%s" "x-access-token";; *) printf "%s" "$GITHUB_TOKEN";; esac\n');ask.chmod(0o700)
        env={**os.environ,'GIT_ASKPASS':str(ask),'GIT_TERMINAL_PROMPT':'0'}
        subprocess.run(['git','-C',str(root),'push','origin','HEAD:main'],env=env,check=True)
    return git('rev-parse','HEAD')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',default=str(ROOT));ap.add_argument('--preview-dir');ap.add_argument('--only');ap.add_argument('--push',action='store_true');ap.add_argument('--report',required=True);a=ap.parse_args();root=Path(a.root).resolve()
    if a.preview_dir:
        if a.push:raise SystemExit('Preview cannot push')
        dest=Path(a.preview_dir).resolve()
        if dest.exists():raise SystemExit('Preview directory already exists')
        shutil.copytree(root,dest,ignore=shutil.ignore_patterns('.git','__pycache__'));root=dest
    report={}
    try:
        report=run(root,only=a.only)
        if a.push:
            if os.getenv('GITHUB_ACTIONS')!='true' or not os.getenv('GITHUB_TOKEN'):raise Rejected('PUSH_ONLY_IN_BOUND_NATIVE_WORKFLOW')
            report['publicationCommit']=commit_and_push(root,report)
    except Exception as exc:
        report.update(fatal=str(exc),status='blocked');Path(a.report).parent.mkdir(parents=True,exist_ok=True);Path(a.report).write_text(json.dumps(report,indent=2)+'\n');raise
    report['status']='article-written' if report.get('published') else ('blocked-items-retained' if report.get('remainingBlockers') else ('idle-no-eligible-official-source' if report.get('autonomousResearch',{}).get('status')!='not-run' else 'idle-no-reviewed-new-briefs'))
    Path(a.report).parent.mkdir(parents=True,exist_ok=True);Path(a.report).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
