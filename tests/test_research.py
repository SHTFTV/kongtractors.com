"""Source-first discovery tests: official host, exact model, image preflight and exclusion."""
import io,sys,tempfile,datetime as dt,unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'/'kong_publisher'))
from research import discover_and_draft

class ResearchTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);(self.root/'assets').mkdir()
  self.now=dt.datetime(2026,12,13,12,tzinfo=dt.timezone.utc)
  self.policy={'allowedSourceHosts':['www.kubota.ca'],'allowedImageHosts':['www.kubota.ca'],'imagePolicy':{'ownerAuthorized':True,'authorizationRecord':'Test owner authorization'},'discoveryPages':[{'url':'https://www.kubota.ca/news-events','maxCandidates':4}]}
  self.image_io=io.BytesIO();Image.new('RGB',(1200,675),'#468064').save(self.image_io,format='JPEG');self.image=self.image_io.getvalue()
  self.listing=b'<html><a href="/all-new-bx90-series">All-new Kubota BX90 Sub-Compact Tractor Series</a></html>'
  self.article=b'<html><head><title>All-new Kubota BX90 Sub-Compact Tractor Series</title><meta property="og:title" content="All-new Kubota BX90 Sub-Compact Tractor Series"><meta property="og:image" content="https://www.kubota.ca/media/bx90.jpg"></head><body><article>Kubota introduces its BX90 series. Confirm configuration and availability with an authorized provider.</article></body></html>'
  self.urls=[]
 def tearDown(self):self.tmp.cleanup()
 def fetch(self,url):
  self.urls.append(url)
  return {'https://www.kubota.ca/news-events':self.listing,'https://www.kubota.ca/all-new-bx90-series':self.article,'https://www.kubota.ca/media/bx90.jpg':self.image}[url]
 def test_discover_model_and_cache_designated_official_image_before_drafting(self):
  b,r=discover_and_draft(self.root,self.policy,self.fetch,self.now,set(),set(),{'blocked':{},'excluded':{}})
  self.assertEqual(r['status'],'drafted');self.assertEqual(b['model'],'BX90');self.assertEqual(b['publicationMode'],'autonomous-researched')
  self.assertEqual(self.urls[-1],b['media']['sourceImageUrl']);self.assertEqual((b['media']['width'],b['media']['height']),(1600,900))
  self.assertTrue((self.root/b['media']['path']).is_file())
  with Image.open(self.root/b['media']['path']) as rendered:
   self.assertEqual(rendered.size,(1600,900));self.assertEqual(rendered.format,'JPEG')
  self.assertIn(b['media']['sourceUrl'],b['sources'][0]['url'])
 def test_model_variants_keep_suffix_and_extract_official_comparison(self):
  self.policy['allowedSourceHosts']=['www.takeuchi-us.com'];self.policy['allowedImageHosts']=['www.takeuchi-us.com'];self.policy['discoveryPages']=[{'url':'https://www.takeuchi-us.com/news','maxCandidates':4}]
  listing=b'<a href="/news/tb3150">New Takeuchi TB3150 and TB3150R Excavators</a>'
  article=b'<html><head><meta property="og:title" content="New Takeuchi TB3150 and TB3150R Excavators"><meta property="og:image" content="https://www.takeuchi-us.com/generic-og.jpg"></head><body><img src="/tb3150-action.jpg" alt="TB3150 excavator working in dirt"><p>Takeuchi TB3150 has a boom swing system, while the TB3150R has a reduced tail swing design. The TB3150 has an operating weight of 34,835 lb., while the TB3150R weighs in at 35,155 lbs.</p></body></html>'
  def fetch(url):
   if url=='https://www.takeuchi-us.com/news':return listing
   if url=='https://www.takeuchi-us.com/news/tb3150':return article
   if url=='https://www.takeuchi-us.com/tb3150-action.jpg':return self.image
   raise KeyError(url)
  b,r=discover_and_draft(self.root,self.policy,fetch,self.now,set(),set(),{'blocked':{},'excluded':{}})
  self.assertEqual(b['model'],'TB3150');self.assertEqual(b['relatedModels'],['TB3150R'])
  self.assertEqual(b['media']['sourceImageUrl'],'https://www.takeuchi-us.com/tb3150-action.jpg')
  self.assertIn('34,835 lb',b['bodyHtml']);self.assertIn('reduced tail swing',b['bodyHtml'])
 def test_reject_paid_page_before_fetching_its_image(self):
  def paid(url):
   if url=='https://www.kubota.ca/all-new-bx90-series':return self.article.replace(b'Confirm configuration',b'Paid partnership. Confirm configuration')
   return self.fetch(url)
  b,r=discover_and_draft(self.root,self.policy,paid,self.now,set(),set(),{'blocked':{},'excluded':{}})
  self.assertIsNone(b);self.assertEqual(len(r['excluded']),1);self.assertFalse(any(x.endswith('bx90.jpg') for x in self.urls))
 def test_generic_about_page_is_ignored_even_if_it_mentions_a_model(self):
  self.listing=b'<a href="/about-us">About Takeuchi</a><a href="/all-new-bx90-series">All-new Kubota BX90 Sub-Compact Tractor Series</a>'
  b,r=discover_and_draft(self.root,self.policy,self.fetch,self.now,set(),set(),{'blocked':{},'excluded':{}})
  self.assertEqual(b['model'],'BX90');self.assertNotIn('https://www.kubota.ca/about-us',self.urls)
 def test_explicit_official_announcement_seed_is_checked_and_published_candidate(self):
  self.policy['allowedSourceHosts']=['www.takeuchi-us.com'];self.policy['allowedImageHosts']=['www.takeuchi-us.com']
  self.policy['discoveryPages']=[{'url':'https://www.takeuchi-us.com/news','maxCandidates':4,'sourceUrls':['https://www.takeuchi-us.com/news/tb3150']}]
  article=b'<html><head><title>New Takeuchi TB3150 and TB3150R Excavators</title><meta property="og:image" content="https://www.takeuchi-us.com/tb3150.jpg"></head><body>TB3150 boom swing system. TB3150R reduced tail swing design.</body></html>'
  def fetch(url):
   if url=='https://www.takeuchi-us.com/news':return b'<html></html>'
   if url=='https://www.takeuchi-us.com/news/tb3150':return article
   if url=='https://www.takeuchi-us.com/tb3150.jpg':return self.image
   raise KeyError(url)
  b,r=discover_and_draft(self.root,self.policy,fetch,self.now,set(),set(),{'blocked':{},'excluded':{}})
  self.assertEqual(b['model'],'TB3150');self.assertEqual(b['relatedModels'],['TB3150R'])
 def test_undersized_official_image_is_rejected_before_any_local_image_is_written(self):
  small=io.BytesIO();Image.new('RGB',(320,180),'#468064').save(small,format='JPEG')
  def fetch(url):
   if url=='https://www.kubota.ca/news-events':return self.listing
   if url=='https://www.kubota.ca/all-new-bx90-series':return self.article
   if url=='https://www.kubota.ca/media/bx90.jpg':return small.getvalue()
   raise KeyError(url)
  b,r=discover_and_draft(self.root,self.policy,fetch,self.now,set(),set(),{'blocked':{},'excluded':{}})
  self.assertIsNone(b);self.assertIn('OFFICIAL_IMAGE_DIMENSIONS_UNUSABLE',[x['reason'] for x in r['skipped']])
  self.assertEqual(list((self.root/'assets').glob('kong-auto-*.jpg')),[])
 def test_duplicate_model_is_skipped_before_image_processing(self):
  b,r=discover_and_draft(self.root,self.policy,self.fetch,self.now,set(),{'BX90'},{'blocked':{},'excluded':{}})
  self.assertIsNone(b);self.assertIn('MODEL_ALREADY_PUBLISHED',[x['reason'] for x in r['skipped']]);self.assertFalse(any(x.endswith('bx90.jpg') for x in self.urls))
if __name__=='__main__':unittest.main()
