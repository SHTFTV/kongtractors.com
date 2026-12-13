"""Bounded, source-first autonomous discovery and drafting from official manufacturer pages."""
import datetime as dt
import hashlib
import html
import io
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from zoneinfo import ZoneInfo

PACIFIC=ZoneInfo('America/Los_Angeles')
MODEL_RE=re.compile(r'\b(?:KX|SVL|BX|RTV|SK|JT|TB|TL|TCR|CS|CW|CD|JT\d{2})\s?\d{2,4}(?:-\d{1,3})?[A-Z]?\b',re.I)
SPONSOR=re.compile(r'\b(?:sponsored|advertorial|paid\s+(?:partnership|promotion|placement|content))\b',re.I)

class Page(HTMLParser):
    def __init__(self):
        super().__init__();self.meta={};self.links=[];self.images=[];self.parts=[];self.active=None;self.title=False;self.title_text=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='meta':
            key=a.get('property') or a.get('name') or ''
            if key:self.meta[key.lower()]=a.get('content','')
        if tag=='title':self.title=True
        if tag=='a':
            self.active={'href':a.get('href',''),'text':[]}
        if tag=='img' and a.get('src'):self.images.append((a.get('src'),a.get('alt','')))
        if tag in ('script','style','noscript'):self.parts.append(('skip',1))
    def handle_endtag(self,tag):
        if tag=='a' and self.active:
            self.active['text']=' '.join(self.active['text']).strip()
            self.links.append(self.active);self.active=None
        if tag=='title':self.title=False
        if tag in ('script','style','noscript') and self.parts and self.parts[-1]==('skip',1):self.parts.pop()
    def handle_data(self,data):
        if self.active:self.active['text'].append(data)
        if self.title:self.title_text.append(data)
        self.parts.append(data)

def parse(raw):
    p=Page();p.feed(raw.decode('utf-8',errors='replace'));return p

def visible(p):
    # HTMLParser records skip sentinels; remove script/style content via a second lean pass.
    class Text(HTMLParser):
        def __init__(self):super().__init__();self.skip=0;self.parts=[]
        def handle_starttag(self,t,a):
            if t in ('script','style','noscript'):self.skip+=1
        def handle_endtag(self,t):
            if t in ('script','style','noscript') and self.skip:self.skip-=1
        def handle_data(self,d):
            if not self.skip:self.parts.append(d)
    t=Text();t.feed(p.decode('utf-8',errors='replace') if isinstance(p,bytes) else p);return ' '.join(' '.join(t.parts).split())

def stable_source_digest(raw):
    return hashlib.sha256(visible(raw).encode('utf-8')).hexdigest()

def model_from(text):
    found=MODEL_RE.findall(text or '')
    for value in found:
        token=re.sub(r'\s+','',value).upper()
        if token not in {'JT'}:return token
    return None

def _font(size,bold=False):
    from PIL import ImageFont
    paths=['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf']
    for path in paths:
        try:return ImageFont.truetype(path,size)
        except OSError:pass
    return ImageFont.load_default()

def _wrap(draw,text,font,max_width):
    words=text.split();lines=[];line=''
    for word in words:
        candidate=(line+' '+word).strip()
        if line and draw.textbbox((0,0),candidate,font=font)[2]>max_width:
            lines.append(line);line=word
        else:line=candidate
    if line:lines.append(line)
    return lines

def build_cover(root,slug,model,raw,image_url,source_url,authorization_record):
    from PIL import Image,ImageDraw,ImageOps
    try:
        image=Image.open(io.BytesIO(raw)).convert('RGB')
    except Exception as exc:raise ValueError('OFFICIAL_IMAGE_DECODE_FAILED') from exc
    w,h=image.size
    if w<600 or h<350 or w*h>50000000:raise ValueError('OFFICIAL_IMAGE_DIMENSIONS_UNUSABLE')
    canvas=Image.new('RGB',(1600,900),'#101110');draw=ImageDraw.Draw(canvas)
    maxw,maxh=1080,860;scale=min(maxw/w,maxh/h,1.0);size=(int(w*scale),int(h*scale))
    image=ImageOps.contain(image,size);canvas.paste(image,((maxw-image.width)//2,(900-image.height)//2))
    draw.rectangle((1080,0,1600,900),fill='#171918');draw.rectangle((1080,0,1114,900),fill='#d5392d')
    draw.text((1160,92),'KONG JOURNAL',font=_font(25,True),fill='#e5e5e1')
    draw.text((1160,158),'FIELD GUIDE',font=_font(20,True),fill='#da5147')
    f=_font(56,True)
    y=235
    for line in _wrap(draw,model,f,370):
        draw.text((1160,y),line,font=f,fill='#fffdf8');y+=72
    draw.line((1160,y+26,1518,y+26),fill='#da5147',width=6)
    desc='PLAN THE JOB. CONFIRM THE MACHINE.'
    for line in _wrap(draw,desc,_font(22,True),355):
        draw.text((1160,y+70),line,font=_font(22,True),fill='#d7dad6');y+=40
    mascot=root/'assets/kong-gorilla-face.png'
    if mascot.is_file():
        mark=Image.open(mascot).convert('RGBA');mark.thumbnail((110,100));canvas.paste(mark,(1160,690),mark)
    draw.text((1160,822),'KONGTRACTORS.COM',font=_font(16,True),fill='#b9bfbb')
    out=io.BytesIO();canvas.save(out,format='JPEG',quality=91,optimize=True,progressive=True)
    data=out.getvalue()
    try:
        rendered=Image.open(io.BytesIO(data));rendered.verify()
        rendered=Image.open(io.BytesIO(data))
        if rendered.format!='JPEG' or rendered.size!=(1600,900):raise ValueError('RENDERED_IMAGE_INVALID')
    except Exception as exc:raise ValueError('RENDERED_IMAGE_VALIDATION_FAILED') from exc
    path=f'assets/kong-auto-{slug}.jpg';(root/path).write_bytes(data)
    return {'path':path,'alt':f'{model} manufacturer image with Kong editorial panel; confirm the exact configuration with the provider.','creditText':'Manufacturer image from the official source page; Kong added an editorial title panel.','creditHtml':f'Manufacturer image from the <a href="{html.escape(source_url,quote=True)}">official source page</a>; Kong added an editorial title panel.','sourceUrl':source_url,'sourceImageUrl':image_url,'sha256':hashlib.sha256(data).hexdigest(),'width':1600,'height':900,'rights':{'basis':authorization_record,'attribution':'Official manufacturer source page linked above'}}

def make_article(root,policy,fetch,now,item_url,feed_url,used_models):
    host=urlsplit(item_url).hostname
    if host not in policy['allowedSourceHosts']:raise ValueError('DISCOVERED_SOURCE_HOST_NOT_APPROVED')
    raw=fetch(item_url);p=parse(raw);text=visible(raw)
    if SPONSOR.search(text):raise ValueError('EXCLUDED_PAID_OR_SPONSORED_SOURCE')
    title=p.meta.get('og:title') or ''.join(p.title_text).strip()
    title_tokens=list(dict.fromkeys(re.sub(r'\s+','',x).upper() for x in MODEL_RE.findall(title)))
    model_tokens=title_tokens or list(dict.fromkeys(re.sub(r'\s+','',x).upper() for x in MODEL_RE.findall(text)))
    model=model_tokens[0] if model_tokens else None
    if not model:raise ValueError('NO_EXACT_MODEL_TOKEN')
    if any(x in used_models for x in model_tokens):raise ValueError('MODEL_ALREADY_PUBLISHED')
    image_url=next((u for u,a in p.images if any(token.lower() in a.lower() for token in model_tokens)),None)
    if not image_url:image_url=p.meta.get('og:image') or p.meta.get('twitter:image')
    if not image_url:raise ValueError('OFFICIAL_IMAGE_NOT_DESIGNATED')
    image_url=urljoin(item_url,image_url);image_host=urlsplit(image_url).hostname
    if urlsplit(image_url).scheme!='https' or image_host not in policy.get('allowedImageHosts',policy['allowedSourceHosts']):raise ValueError('OFFICIAL_IMAGE_HOST_NOT_APPROVED')
    image_raw=fetch(image_url)
    brand='Kubota' if 'kubota' in host.lower() else 'Ditch Witch' if 'ditchwitch' in host.lower() else 'Takeuchi' if 'takeuchi' in host.lower() else host.split('.')[-2].title()
    paragraphs=[
      f'The manufacturer names {model} in the official source linked below. Treat that model identifier as the starting point: ask the provider to confirm the exact machine, year or series, fitted cab or canopy, and the attachment package being offered. A family name alone does not confirm that two configurations match.',
      'Describe the work before comparing machines. Share the ground conditions, available working space, access route, overhead constraints and where materials or spoil need to go. Ask the provider to confirm which configuration suits those conditions and what should be checked on site before delivery.',
      'Request the manufacturer literature for the exact model and configuration. Compare only the dimensions, operating weight, capacity and operating limits that the applicable official document actually lists. Do not infer a rating from a similarly named model or from a photograph.',
      'Put the practical details in the quote: machine and attachments, transport, operator if needed, delivery and pickup, expected schedule, and who confirms the final setup. Ask the provider to call out any assumption that could change the price or make the planned route unsuitable.',
      'Before work starts, have the provider and operator confirm the delivered machine against the agreed scope and review the manufacturer instructions for the specific configuration. Record any changes before the work proceeds. Kong helps connect equipment users with providers; availability and suitability are confirmed directly for each job.'
    ]
    if len(model_tokens)>1:
        pair=' and '.join(model_tokens[:2])
        differences=[]
        if re.search(r'\bboom swing system\b',text,re.I):differences.append(f'{brand} describes {model_tokens[0]} with a boom swing system')
        if re.search(r'\breduced tail swing design\b',text,re.I):differences.append(f'{model_tokens[1]} with a reduced tail swing design')
        weight=re.search(r'TB3150 has an operating weight of ([\d,]+)\s*lb\.?[^.]*?(?:while|whereas)[^.]*?TB3150R weighs in at ([\d,]+)\s*lbs?',text,re.I)
        details='; '.join(differences)
        if weight:details+=('; ' if details else '')+f'the release lists {model_tokens[0]} at {weight.group(1)} lb and {model_tokens[1]} at {weight.group(2)} lb'
        if not details:details='the release presents distinct equipment variants'
        paragraphs[0]=f'{brand}’s official announcement distinguishes {pair}. {details}. Compare the published configuration details against the actual work area, delivery route and attachment plan; have the provider confirm the exact machine and current literature before booking.'
        paragraphs[2]=f'Use the official announcement as a model-family comparison, then request the applicable manual and specification sheet for {pair}. Confirm any ratings, dimensions, transport weight and operating limits for the exact machine and fitted equipment; do not substitute a family-level figure for the delivered configuration.'
    slug_basis='-'.join(model_tokens[:2]) if len(model_tokens)>1 else model
    slug=re.sub(r'[^a-z0-9]+','-',slug_basis.lower()).strip('-')+'-job-fit-and-quote-planning'

    article_title=f'{model}: plan the job and confirm the configuration before booking' if len(model_tokens)==1 else f'{model_tokens[0]} and {model_tokens[1]}: compare the configurations before booking'
    description=f'A source-first planning guide for {model if len(model_tokens)==1 else " and ".join(model_tokens[:2])}: confirm configurations, site conditions, attachments, delivery and quote with the equipment provider.'
    headings=['Start with the exact model','Describe the work and site','Check the applicable manufacturer literature','Put the complete scope in the quote','Confirm the delivered configuration']
    body=''.join(f'<h2>{html.escape(headings[i])}</h2><p>{html.escape(paragraphs[i])} <a href="{html.escape(item_url,quote=True)}">{html.escape(title or "Official manufacturer source")}</a></p>' for i in range(len(headings)))
    body+='<p><a href="https://kongtractors.com/contractors/">Find an equipment provider or operator through Kongtractors</a>.</p>'
    media_label=' / '.join(model_tokens[:2])
    media=build_cover(root,slug,media_label,image_raw,image_url,item_url,policy['imagePolicy']['authorizationRecord'])
    token=model
    candidate={'id':'auto-'+slug,'brand':brand,'slug':slug,'model':model,'relatedModels':model_tokens[1:],'title':article_title,'description':description,'deck':f'Confirm {model}, its configuration and the jobsite plan before committing to the machine or delivery.','category':'KONG JOURNAL · EQUIPMENT PLANNING','useCase':'exact-model job fit, configuration and quote planning','sourceCanonicalUrl':item_url,'sources':[{'url':item_url,'label':title or 'Official manufacturer source','type':'html','requiredText':model_tokens}],'media':media,'bodyHtml':body,'editorialNote':f'Automatically researched from an official manufacturer page and its designated image. No hands-on test, local stock or manufacturer affiliation is claimed; confirm the machine and availability with the provider.','publicationMode':'autonomous-researched','research':{'status':'checks-passed','discoveryPage':feed_url,'sourceUrl':item_url,'sourceSha256':stable_source_digest(raw),'imageUrl':image_url,'imageSha256':hashlib.sha256(image_raw).hexdigest(),'modelToken':token,'modelTokens':model_tokens,'researchedAt':now.isoformat(),'pipeline':'bounded-official-page-v1'}}
    return candidate

def discover_and_draft(root,policy,fetch,now,used_sources,used_models,state):
    result={'status':'checked','feeds':[],'considered':0,'drafted':None,'blocked':[],'excluded':[],'skipped':[]}
    for feed in policy.get('discoveryPages',[]):
        feed_id='discovery:'+feed['url']
        prior=state.get('blocked',{}).get(feed_id)
        if prior and dt.datetime.fromisoformat(prior['nextAttempt'])>now:
            result['skipped'].append({'id':feed_id,'reason':'blocked-backoff','blocker':prior['reason']});continue
        try:
            seed=fetch(feed['url']);listing=parse(seed);feed_status={'url':feed['url'],'status':'ok','links':0}
        except Exception as exc:
            reason='RESEARCH_FEED_FETCH_FAILED:'+str(exc);row={'id':feed_id,'reason':reason,'observedAt':now.isoformat(),'nextAttempt':(now+dt.timedelta(hours=6)).isoformat()}
            state.setdefault('blocked',{})[feed_id]=row;result['blocked'].append(row);result['feeds'].append({'url':feed['url'],'status':'failed','reason':reason});continue
        state.setdefault('blocked',{}).pop(feed_id,None)
        candidates=[]
        for direct in feed.get('sourceUrls',[]):
            item_url=direct if isinstance(direct,str) else direct.get('url','')
            if not item_url:continue
            u=urlsplit(item_url)
            if u.scheme!='https' or u.hostname not in policy['allowedSourceHosts']:continue
            item_url=u._replace(fragment='',query='').geturl()
            if item_url not in used_sources and not any(x['url']==item_url for x in candidates):
                candidates.append({'url':item_url,'title':(direct.get('title','') if isinstance(direct,dict) else '')})
        for link in listing.links:
            if not link['href']:continue
            url=urljoin(feed['url'],link['href'])
            u=urlsplit(url)
            if u.scheme!='https' or u.hostname not in policy['allowedSourceHosts'] or u.path.rstrip('/')==urlsplit(feed['url']).path.rstrip('/'):continue
            if any(x in u.path.lower() for x in ('/tag/','/category/','/page/','/author/')):continue
            base_path=urlsplit(feed['url']).path.rstrip('/')
            is_article_path=bool(base_path) and u.path.startswith(base_path+'/')
            if not is_article_path and model_from(link['text']) is None:continue
            url=u._replace(fragment='',query='').geturl()
            if url in used_sources or any(x['url']==url for x in candidates):continue
            anchor=link['text']
            if len(anchor)<12:continue
            candidates.append({'url':url,'title':anchor})
        feed_status['links']=len(candidates);result['feeds'].append(feed_status)
        for item in candidates[:int(feed.get('maxCandidates',12))]:
            result['considered']+=1
            try:
                b=make_article(root,policy,fetch,now,item['url'],feed['url'],used_models)
                model=b['model'];usecase=b['useCase'];key=b['id'];model_key=model.upper().replace(' ','')
                if model_key in used_models or model in used_models or (model,usecase) in used_models or ('/blog/'+b['slug']+'.html') in used_sources:
                    result['skipped'].append({'id':key,'reason':'model-or-source-already-published'});continue
                backoff=state.get('blocked',{}).get(key)
                if backoff and dt.datetime.fromisoformat(backoff['nextAttempt'])>now:
                    result['skipped'].append({'id':key,'reason':'blocked-backoff','blocker':backoff['reason']});continue
                result['drafted']=b;result['status']='drafted';state.get('blocked',{}).pop(key,None);return b,result
            except Exception as exc:
                reason=str(exc)
                if reason=='EXCLUDED_PAID_OR_SPONSORED_SOURCE':
                    row={'id':item['url'],'sourceCanonicalUrl':item['url'],'reason':reason,'excludedAt':now.isoformat()}
                    state.setdefault('excluded',{})[item['url']]=row;result['excluded'].append(row)
                else:
                    result['skipped'].append({'url':item['url'],'reason':reason})
        if result['blocked']:
            result['status']='blocked'
    return None,result
