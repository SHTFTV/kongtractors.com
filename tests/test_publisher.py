"""Behavioral tests against isolated repository copies; no production writes."""
import subprocess,re,hashlib
import copy,datetime as dt,importlib.util,json,shutil,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('kong_writer',ROOT/'scripts/kong_publisher/publish.py');writer=importlib.util.module_from_spec(spec);spec.loader.exec_module(writer)
class PublisherTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)/'repo';shutil.copytree(ROOT,self.root,ignore=shutil.ignore_patterns('.git','__pycache__'))
  self.now=dt.datetime(2026,11,13,20,0,tzinfo=dt.timezone.utc);self.path=self.root/'editorial/briefs/ditch-witch-sk800.json';self.brief=json.loads(self.path.read_text())
  # Fixtures start before this reviewed brief's publication even when tests run
  # on a later production commit that already contains the article and ledger.
  (self.root/writer.STATE).unlink(missing_ok=True)
  (self.root/'blog'/(self.brief['slug']+'.html')).unlink(missing_ok=True)
  for rel in ['index.html','blog/index.html']:
   f=self.root/rel;f.write_text(re.sub(r'<a class="kj-card" href="/blog/'+re.escape(self.brief['slug'])+r'\.html">.*?</a>','',f.read_text(),flags=re.S))
  self.policy=json.loads((self.root/'editorial/publisher-policy.json').read_text());self.register={'version':self.policy['sharedPreflight']['version'],'cases':[]};self.policy['sharedPreflight']['canonicalJsonSha256']=writer.stable(self.register);self.save_policy()
 def test_new_briefs_require_long_form_and_faqs(self):
  now=dt.datetime(2026,12,14,4,tzinfo=dt.timezone.utc)
  draft={'bodyHtml':'<p>'+'word '*1999+'</p>'}
  with self.assertRaisesRegex(writer.Rejected,'EXPAND_ARTICLE'):
   writer.check_article_quality(draft,self.policy,now)
  draft['bodyHtml']+='<p>last</p>'
  with self.assertRaisesRegex(writer.Rejected,'ADD_VISIBLE_FAQS'):
   writer.check_article_quality(draft,self.policy,now)
  draft['faqs']=[['What is quoted?','The operator and the drill.']]
  writer.check_article_quality(draft,self.policy,now)
 def tearDown(self):self.tmp.cleanup()
 def save_policy(self):(self.root/'editorial/publisher-policy.json').write_text(json.dumps(self.policy))
 def save(self,b=None):self.path.write_text(json.dumps(b or self.brief))
 def fetch(self,url):
  if url==self.policy['sharedPreflight']['url']:return json.dumps(self.register).encode()
  for s in self.brief['sources']:
   if s['url']==url:
    if s['type']=='pdf':return b'%PDF-fixture'
    return ('<html><body>'+' '.join(s.get('requiredText',[]))+'</body></html>').encode()
  return b'<html>SK800 landscape rental</html>'
 def fixtures(self):
  self.brief['review']['desktopPhoneVisualCheck']='passed'
  for s in self.brief['sources']:
   if s['type']=='pdf':s['sha256']=writer.digest(b'%PDF-fixture')
  self.save()
 def run_writer(self,fetch=None,now=None):return writer.run(self.root,fetch or self.fetch,now or self.now)
 def test_writer_emits_article_and_all_discovery_outputs_then_deduplicates(self):
  self.fixtures();r=self.run_writer();self.assertEqual(len(r['published']),1);pub=r['published'][0]
  for path in ['blog/'+self.brief['slug']+'.html','index.html','blog/index.html','feed.xml','sitemap.xml']:
   self.assertIn(pub['url'] if path.endswith('.xml') else self.brief['title'],(self.root/path).read_text())
  self.assertEqual(self.run_writer()['changedPaths'],[])
 def test_blocked_item_does_not_stall_other_brief(self):
  self.fixtures();bad=copy.deepcopy(self.brief);bad.update(id='blocked-fixture',slug='blocked-test-fixture',sourceCanonicalUrl='https://www.ditchwitch.com/blocked-fixture/');bad['sources'][0]['url']=bad['sourceCanonicalUrl'];(self.root/'editorial/briefs/000-blocked.json').write_text(json.dumps(bad))
  def fetch(u):
   if '/blocked-fixture/' in u:raise writer.Rejected('SOURCE_FETCH_FAILED_FIXTURE')
   return self.fetch(u)
  r=self.run_writer(fetch);self.assertEqual(len(r['blocked']),1);self.assertEqual(len(r['published']),1);self.assertIn('blocked-fixture',json.loads((self.root/writer.STATE).read_text())['blocked'])
 def test_source_failure_then_success_clears_persistent_blocker(self):
  self.fixtures()
  def fail(u):
   if u==self.brief['sourceCanonicalUrl']:raise writer.Rejected('SOURCE_TEMPORARILY_DOWN')
   return self.fetch(u)
  self.assertEqual(len(self.run_writer(fail)['blocked']),1);self.assertEqual(self.run_writer()['published'],[])
  r=self.run_writer(now=self.now+dt.timedelta(hours=7));self.assertEqual(len(r['published']),1);self.assertEqual(r['remainingBlockers'],[])
 def test_paid_disclosure_is_durable_and_never_rescued(self):
  self.fixtures()
  def paid(u):
   if u==self.brief['sourceCanonicalUrl']:return b'<article>SK800 landscape rental. Paid partnership.</article>'
   return self.fetch(u)
  r=self.run_writer(paid);self.assertEqual(len(r['excluded']),1);self.assertEqual(r['published'],[]);self.assertEqual(self.run_writer()['published'],[]);self.assertEqual(self.run_writer()['skipped'][0]['reason'],'durably-excluded')
 def test_incomplete_review_cannot_publish(self):
  self.fixtures();self.brief['review']['desktopPhoneVisualCheck']='pending';self.save();self.assertEqual(self.run_writer()['published'],[])
 def test_changed_image_is_blocked_before_site_files_written(self):
  self.fixtures();path=self.root/self.brief['media']['path'];path.write_bytes(path.read_bytes()+b'changed');before=(self.root/'index.html').read_bytes();r=self.run_writer();self.assertEqual(r['published'],[]);self.assertEqual(before,(self.root/'index.html').read_bytes())
 def test_shared_policy_change_fails_closed(self):
  self.register['version']='unexpected';self.assertRaises(writer.Rejected,self.run_writer)
 def test_exact_kong_rejection_remains_held(self):
  self.register['cases']=[{'site':'kongtractors.com','operation':'unattended_repository_write','state':'rejected-held','id':'fixture-held'}];self.policy['sharedPreflight']['canonicalJsonSha256']=writer.stable(self.register);self.save_policy();self.assertRaises(writer.Rejected,self.run_writer)
 def test_code_change_requires_reviewed_manifest(self):
  f=self.root/'scripts/kong_publisher/publish.py';f.write_text(f.read_text()+'\n# changed\n');self.assertRaises(writer.Rejected,self.run_writer)
 def test_one_article_per_pacific_day(self):
  self.fixtures();b=copy.deepcopy(self.brief);b.update(id='second-fixture',slug='second-test-fixture',model='fixture-model',useCase='fixture-only',sourceCanonicalUrl='https://www.ditchwitch.com/second-fixture/');b['sources'][0]['url']=b['sourceCanonicalUrl'];(self.root/'editorial/briefs/zzz-second.json').write_text(json.dumps(b));r=self.run_writer();self.assertEqual(len(r['published']),1);self.assertTrue(any(s['reason']=='one-new-article-per-Pacific-day' for s in r['skipped']))

 def test_autonomous_research_publishes_only_after_official_source_and_image_checks(self):
  for path in (self.root/'editorial/briefs').glob('*.json'):path.rename(path.with_suffix('.fixture'))
  self.policy['discoveryPages']=[{'url':'https://www.kubota.ca/news-events','maxCandidates':4}]
  self.policy['allowedImageHosts']=['www.kubota.ca'];self.policy['imagePolicy']={'ownerAuthorized':True,'authorizationRecord':'Owner authorized autonomous research and publishing for Kong on 2026-12-13; use and credit official manufacturer page images for editorial articles.'}
  self.save_policy()
  from PIL import Image
  import io
  buf=io.BytesIO();Image.new('RGB',(1200,675),'#468064').save(buf,format='JPEG');image=buf.getvalue()
  listing=b'<html><a href="/all-new-bx90-series">All-new Kubota BX90 Sub-Compact Tractor Series</a></html>'
  article=b'<html><head><title>All-new Kubota BX90 Sub-Compact Tractor Series</title><meta property="og:title" content="All-new Kubota BX90 Sub-Compact Tractor Series"><meta property="og:image" content="https://www.kubota.ca/media/bx90.jpg"></head><body><article>Kubota introduces its BX90 series. Confirm configuration and availability with an authorized provider.</article></body></html>'
  article_fetches={'count':0}
  def fetch(url):
   if url==self.policy['sharedPreflight']['url']:return json.dumps(self.register).encode()
   if url=='https://www.kubota.ca/news-events':return listing
   if url=='https://www.kubota.ca/all-new-bx90-series':
    article_fetches['count']+=1
    return article if article_fetches['count']==1 else article.replace(b'</body>',b'<script nonce="changed">volatile</script></body>')
   if url=='https://www.kubota.ca/media/bx90.jpg':return image
   raise writer.Rejected('unexpected URL '+url)
  result=writer.run(self.root,fetch,self.now)
  self.assertEqual(result['status'],'article-written')
  self.assertEqual(result['published'][0]['publicationMode'],'autonomous-researched')
  self.assertIn('assets/kong-auto-bx90-job-fit-and-quote-planning.jpg',result['changedPaths'])
  self.assertIn('operations/branded-media.json',result['changedPaths'])
  self.assertEqual(result['autonomousResearch']['status'],'drafted')
 def test_repair_published_article_uses_model_specific_manufacturer_photo(self):
  from PIL import Image
  import io
  slug='tb3150-tb3150r-job-fit-and-quote-planning'
  url='https://www.takeuchi-us.com/fake-tb3150-product-photo.jpg'
  product='https://www.takeuchi-us.com/equipment/excavators/tb3150'
  buf=io.BytesIO();Image.new('RGB',(1200,675),'#345b41').save(buf,format='JPEG');photo=buf.getvalue()
  initial=writer.build_cover(self.root,slug,'TB3150',photo,url,product,self.policy['imagePolicy']['authorizationRecord'])
  old_sha=initial['sha256'];relative='/'+initial['path'];bad_rel=relative+'?v='+old_sha[:12]+'?v='+old_sha[:12]
  bad_url='https://kongtractors.com'+bad_rel
  pub={'slug':slug,'id':'auto-'+slug,'url':'https://kongtractors.com/blog/'+slug+'.html','title':'TB3150 and TB3150R: compare configurations','datePublished':'2026-12-12T19:20:06-08:00','model':'TB3150','useCase':'exact-model job fit, configuration and quote planning','sourceCanonicalUrl':'https://www.takeuchi-us.com/news/launch','featuredImage':'https://kongtractors.com'+relative+'?v='+old_sha[:12],'featuredImageSha256':old_sha,'status':'written-awaiting-live-verification','publicationCommit':'old'}
  state={'version':1,'published':[pub],'blocked':{},'excluded':{}}
  (self.root/writer.STATE).write_text(json.dumps(state))
  article_path=self.root/'blog'/(slug+'.html')
  article_path.write_text('<html><head><meta property="og:image" content="'+bad_url+'"><meta name="twitter:image" content="'+bad_url+'"><script type="application/ld+json">{"image":{"url":"'+bad_url+'"}}</script></head><body><figure><img class="lx-cover" src="'+bad_rel+'" width="1600" height="900" alt="old alt"><figcaption>old credit</figcaption></figure></body></html>')
  (self.root/'index.html').write_text('<img src="'+bad_rel+'">');(self.root/'blog/index.html').write_text('<img src="'+bad_rel+'">')
  ledger_path=self.root/'operations/branded-media.json';ledger=json.loads(ledger_path.read_text())
  ledger['records'].append({'article':'/blog/'+slug+'.html','asset':relative,'sourceUrl':product,'sourceImage':url,'assetSha256':old_sha,'credit':'Old'})
  ledger_path.write_text(json.dumps(ledger))
  self.policy['imageRepairs']=[{'slug':slug,'model':'TB3150','productSourceUrl':product,'sourceImageUrl':url,'alt':'Takeuchi TB3150 excavator working at a jobsite; Kong added an editorial panel.'}]
  outputs,repaired=writer.repair_published_images(self.root,self.policy,state,lambda u:photo,self.now)
  self.assertEqual(len(repaired),1);self.assertEqual(repaired[0]['status'],'written-awaiting-live-verification')
  self.assertEqual(repaired[0]['featuredImageSha256'],old_sha)
  new_url=repaired[0]['featuredImage'];new_relative=new_url.removeprefix('https://kongtractors.com')
  page=outputs['blog/'+slug+'.html']
  self.assertIn('alt="Takeuchi TB3150 excavator working at a jobsite; Kong added an editorial panel."',page)
  self.assertIn('official TB3150 product page',page)
  self.assertIn('property="og:image" content="'+new_url+'"',page)
  self.assertIn('name="twitter:image" content="'+new_url+'"',page)
  self.assertIn('"url":"'+new_url+'"',page)
  self.assertEqual(page.count('?v='),4)
  self.assertIn(new_relative,outputs['index.html']);self.assertIn(new_relative,outputs['blog/index.html'])
  self.assertEqual(writer.digest(outputs['assets/kong-auto-'+slug+'.jpg']),old_sha)
  updated_ledger=json.loads(outputs['operations/branded-media.json']);record=next(x for x in updated_ledger['records'] if x['article']=='/blog/'+slug+'.html')
  self.assertEqual(record['sourceImage'],url);self.assertEqual(record['assetSha256'],repaired[0]['featuredImageSha256'])
 def git_fixture(self):
  git=lambda *args:subprocess.run(['git','-C',str(self.root),*args],check=True,capture_output=True,text=True)
  remote=Path(self.tmp.name)/'remote.git';subprocess.run(['git','init','--bare',str(remote)],check=True,capture_output=True)
  git('init','-b','main');git('config','user.name','Test Fixture');git('config','user.email','fixture@example.invalid');git('add','.');git('commit','-m','fixture baseline');git('remote','add','origin',str(remote));git('push','-u','origin','main');return git,remote
 def test_fixed_output_commit_and_fast_forward_push(self):
  self.fixtures();git,remote=self.git_fixture();r=self.run_writer();sha=writer.commit_and_push(self.root,r);self.assertEqual(git('rev-parse','HEAD').stdout.strip(),sha);self.assertEqual(git('rev-parse','origin/main').stdout.strip(),sha);self.assertEqual(git('status','--porcelain').stdout,'')
 def test_concurrent_main_change_is_not_overwritten(self):
  self.fixtures();git,remote=self.git_fixture();peer=Path(self.tmp.name)/'peer';subprocess.run(['git','clone','-b','main',str(remote),str(peer)],check=True,capture_output=True)
  for args in [('config','user.name','Peer Fixture'),('config','user.email','peer@example.invalid')]:subprocess.run(['git','-C',str(peer),*args],check=True,capture_output=True)
  (peer/'peer.txt').write_text('concurrent change')
  for args in [('add','peer.txt'),('commit','-m','peer change'),('push','origin','main')]:subprocess.run(['git','-C',str(peer),*args],check=True,capture_output=True)
  r=self.run_writer();self.assertRaises(writer.Rejected,writer.commit_and_push,self.root,r);self.assertNotEqual(git('rev-parse','HEAD').stdout,git('rev-parse','origin/main').stdout)
if __name__=='__main__':unittest.main()
