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
  self.assertTrue((self.root/b['media']['path']).is_file());self.assertIn(b['media']['sourceUrl'],b['sources'][0]['url'])
 def test_model_variants_keep_suffix_and_extract_official_comparison(self):
  self.policy['allowedSourceHosts']=['www.takeuchi-us.com'];self.policy['allowedImageHosts']=['www.takeuchi-us.com'];self.policy['discoveryPages']=[{'url':'https://www.takeuchi-us.com/news','maxCandidates':4}]
  listing=b'<a href="/news/tb3150">New Takeuchi TB3150 and TB3150R Excavators</a>'
  article=b'<html><head><meta property="og:title" content="New Takeuchi TB3150 and TB3150R Excavators"><meta property="og:image" content="https://www.takeuchi-us.com/tb3150.jpg"></head><body><p>Takeuchi TB3150 has a boom swing system, while the TB3150R has a reduced tail swing design. The TB3150 has an operating weight of 34,835 lb., while the TB3150R weighs in at 35,155 lbs.</p></body></html>'
  def fetch(url):
   if url=='https://www.takeuchi-us.com/news':return listing
   if url=='https://www.takeuchi-us.com/news/tb3150':return article
   if url=='https://www.takeuchi-us.com/tb3150.jpg':return self.image
   raise KeyError(url)
  b,r=discover_and_draft(self.root,self.policy,fetch,self.now,set(),set(),{'blocked':{},'excluded':{}})
  self.assertEqual(b['model'],'TB3150');self.assertEqual(b['relatedModels'],['TB3150R'])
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
 def test_duplicate_model_is_skipped_before_image_processing(self):
  b,r=discover_and_draft(self.root,self.policy,self.fetch,self.now,set(),{'BX90'},{'blocked':{},'excluded':{}})
  self.assertIsNone(b);self.assertIn('MODEL_ALREADY_PUBLISHED',[x['reason'] for x in r['skipped']]);self.assertFalse(any(x.endswith('bx90.jpg') for x in self.urls))
if __name__=='__main__':unittest.main()
