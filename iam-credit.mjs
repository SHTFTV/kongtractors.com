import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

// Upgrade credits already in the source as well as freshly rendered pages.
function qualifyIam(html) {
  const url = 'https://www.industryarmymarketing.com/';
  const credit = 'Powered by <a href="' + url + '" rel="nofollow">Industry Army Marketing</a>';
  const upgrade = section => section
    .replace(/<a\b[^>]*\shref\s*=\s*(["'])https?:\/\/(?:www\.)?industryarmy(?:marketing)?\.(?:com|ca|co)\/?\1[^>]*>/gi, tag => {
      const link = tag.replace(/https?:\/\/(?:www\.)?industryarmy(?:marketing)?\.(?:com|ca|co)\/?/i, url);
      if (!/\srel\s*=/i.test(link)) return link.replace(/^<a\b/i, '<a rel="nofollow"');
      return link.replace(/\srel\s*=\s*(["'])(.*?)\1/i, (_, q, rel) => {
        const tokens = new Set(rel.toLowerCase().split(/\s+/).filter(t => t && t !== 'dofollow'));
        tokens.add('nofollow');
        return ' rel=' + q + [...tokens].join(' ') + q;
      });
    })
    .replace(/(<a\b[^>]*>[\s\S]*?<\/a>)|Powered by Industry Army Marketing/gi,
      (match, anchor) => anchor || credit);
  return html.replace(/<(?:script|style)\b[^>]*>[\s\S]*?<\/(?:script|style)>|<footer\b[^>]*>[\s\S]*?<\/footer>|<div\b[^>]*data-iam-credit[^>]*>[\s\S]*?<\/div>/gi,
    part => /^<(script|style)\b/i.test(part) ? part : upgrade(part));
}

const block = '<div data-iam-credit="true" style="box-sizing:border-box;width:100%;grid-column:1/-1;padding:16px 24px;text-align:center;font-size:12px;line-height:1.5;color:inherit">Powered by <a href="https://www.industryarmymarketing.com/" rel="nofollow" style="color:inherit;text-decoration:underline;text-underline-offset:3px">Industry Army Marketing</a></div>';

function upgrade(html) {
  if (!/<\/body>/i.test(html) || /http-equiv=["']refresh/i.test(html)) return html;
  const result = qualifyIam(html)
    .replace(/(<a\b[^>]*\shref=["']https:\/\/(?:www\.)?industryarmymarketing\.com\/?\?[^"']+["'][^>]*>)(Industry Army Marketing<\/a>)/gi,
      (all, tag, label) => /\srel=/i.test(tag) ? all : tag.replace('<a ', '<a rel="nofollow" ') + label)
    .replace(/(Powered by\s*)<a\b[^>]*href=["']https?:\/\/(?:www\.)?industryarmy(?:marketing)?\.(?:com|ca|co)\/?["'][^>]*>Industry Army Marketing<\/a>/gi,
      (all, prefix) => /(?:nofollow|sponsored)/i.test(all) ? all : prefix + all.slice(prefix.length).replace(/^<a /, '<a rel="nofollow" ').replace(/https?:\/\/(?:www\.)?industryarmy(?:marketing)?\.(?:com|ca|co)\/?/, 'https://www.industryarmymarketing.com/'));
  const visible = result.replace(/<(script|style)\b[^>]*>[\s\S]*?<\/\1>/gi, '');
  if (/data-iam-credit|powered by\s*(?:<[^>]+>\s*)*industry army marketing/i.test(visible)) return result;
  if (/<\/footer>/i.test(visible)) return result.replace(/<\/footer>(?![\s\S]*<\/footer>)/i, block + '</footer>');
  return result.replace(/<\/body>/i, '<footer aria-label="Site credit" style="display:block;width:100%;background:#0c1826;color:#fff">' + block + '</footer></body>');
}

let checked = 0, changed = 0;
function visit(dir) {
  for (const file of readdirSync(dir, { withFileTypes: true })) {
    if (file.name.startsWith('.') || /^(?:node_modules|api|admin|private|scripts|operations|lib|vendor|wp-admin|wp-includes|wp-content|tests?)$/i.test(file.name)) continue;
    const path = join(dir, file.name);
    if (file.isDirectory()) visit(path);
    else if (file.isFile() && /\.html?$/i.test(file.name)) {
      const before = readFileSync(path, 'utf8');
      const after = upgrade(before);
      checked++;
      if (before !== after) {
        writeFileSync(path, after);
        changed++;
      }
    }
  }
}
visit(process.argv[2] || '.');
console.log('IAM credit:', checked, 'HTML files checked,', changed, 'updated');
