import unittest
from unittest.mock import patch
import resolver as r

def make(i,n,a,y):return dict(id=i,title=n,aliases=a,year=y)
def run(q,n=''):return r.resolve(q,n,lambda s:s,{},make)

class ResolverTests(unittest.TestCase):
    def test_link(self):
        self.assertEqual(run('https://movie.douban.com/subject/26359270/?x=1')['matches'][0]['id'],'26359270')
        self.assertIsNone(r.subject('https://example.org/subject/26359270/'))
    def test_html(self):
        html='<div class="result"><div class="title"><h3><a href="https://www.douban.com/link2/?url=https%3A%2F%2Fmovie.douban.com%2Fsubject%2F123456%2F">片名</a></h3><span class="subject-cast">原名: Test / 2024</span></div></div>'
        self.assertEqual(r.parse_full(html),[('123456','片名',['Test'],'2024')])
    @patch('resolver.english',return_value='Test Show')
    @patch('resolver.requests.get')
    def test_regional(self,get,en):
        get.return_value.json.side_effect=[[],[dict(id='123456',title='片名',sub_title='Test Show',type='movie')]]
        self.assertTrue(run('地區譯名','12345678')['matches'][0]['query_exact'])
    @patch('resolver.full',return_value=[('123456','片名',[],'2024')])
    @patch('resolver.requests.get')
    def test_ambiguous(self,get,full):
        get.return_value.json.return_value=[]
        self.assertTrue(run('Test')['matches'][0]['candidateOnly'])
    @patch('resolver.full',side_effect=ValueError())
    @patch('resolver.requests.get',side_effect=r.requests.Timeout())
    def test_network(self,*args):
        self.assertIn('暂不可用',run('Test')['notice'])
if __name__=='__main__':unittest.main()
