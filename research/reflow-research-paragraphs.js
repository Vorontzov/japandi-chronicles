function reflow(html) {
  const plain=s=>s.replace(/<[^>]*>/g,"").replace(/&#x27;|&#39;|&apos;/g,"'").replace(/&amp;/g,"&").replace(/&nbsp;/g," ").trim();
  const words=s=>plain(s).split(/\s+/).filter(Boolean).length;
  const sentenceCount=s=>{let t=plain(s).replace(/\b(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|Fig|No|vs|etc|e\.g|i\.e|approx)\./gi,"").replace(/\b[A-Z]\.(?=\s*[A-Z])/g,"").replace(/(\d)\.(?=\d)/g,"$1");return (t.match(/[.!?](?:["'”’)]*)?(?=\s|$)/g)||[]).length};
  const strongLabel=s=>/^<strong>[\s\S]*<\/strong>$/.test(s)&&sentenceCount(s)===0;
  const block=s=>{const t=plain(s);return !t||/<(?:img|svg|button|input|select|textarea|br|a)\b/i.test(s)||strongLabel(s)||/^(?:Part\s+[IVXLCDM]+\b|Volume\s+[IVXLCDM]+\b|(?:ISBN|Source|Further reading|Read more|Original source label)\s*:|[\d]+\s*[.)]\s+|[•●▪◦]\s*|[-–]\s+|\[)/i.test(t)||/^[\d\s%+.,–-]+$/.test(t)||/\+\d+\s*$/.test(t)||/^[\w.-]+\.(?:com|org|net|co\.jp|dk|se|fi)(?:\+\d+)?\.?$/i.test(t)||/:\s*$/.test(t)};
  const prose=s=>{const t=plain(s),n=words(s);if(block(s)||!/[.!?]["'”’)]?$/.test(t)||n<5)return false;if(n<11&&/^(?:The|A|An)\s+\S+(?:\s+\S+){0,3}\s+(?:who|whose|with|of|for)\b/i.test(t)&&!/\b(?:is|are|was|were|has|have|had|can|could|will|would|does|did)\b/i.test(t))return false;return true};
  const listItem=s=>{const t=plain(s);return !/<(?:a|img|svg|button)\b/i.test(s)&&!strongLabel(s)&&!/^Part\s+[IVXLCDM]+\b/i.test(t)&&!/\+\d+\s*$/.test(t)&&words(s)<=25&&!/:\s*$/.test(t)&&!/^\d+$/.test(t)&&(/^[•●▪◦]\s*/.test(t)||!/[.!?]["'”’)]?$/.test(t)||(!/\b(?:is|are|was|were|has|have|had|can|could|will|would|does|did|should|must|became|becomes|offers|provides|allows|requires|includes|included|suggests|shows|means|describes|explains|creates|created|develops|developed|helps|helped|remains|remained|represents|demonstrates|illustrates)\b/i.test(t)&&! /^(?:This|These|That|They|He|She|It|Understanding|Consider|Imagine|For example|In |By |At |When |If |Why |How )/i.test(t)&&sentenceCount(s)<=1&&!/^(?:The (?:resulting|following|preceding|company|designer|chair|stool|object|project|design|collection)|A (?:designer|company)|An? (?:object|interior))\b/i.test(t)))};
  let merged=0,groups=0,lists=0,items=0;const beforeRuns=[],afterRuns=[];
  function groupProse(a){
    let i=0,out=[];
    while(i<a.length){
      if(!prose(a[i])){out.push("<p>"+a[i++]+"</p>");continue}
      let j=i+1;while(j<a.length&&prose(a[j]))j++;
      const run=a.slice(i,j);beforeRuns.push(run.map(sentenceCount));
      if(run.length===1){out.push("<p>"+run[0]+"</p>");afterRuns.push(run.map(sentenceCount));i=j;continue}
      // Choose boundaries by length and rhetorical transitions. Favor two or more sentences;
      // allow a short standalone paragraph when it introduces a distinct topic.
      const len=run.length,dp=Array(len+1).fill(Infinity),next=Array(len);dp[len]=0;
      for(let k=len-1;k>=0;k--){
        let w=0,ns=0;
        for(let e=k;e<Math.min(len,k+5);e++){
          w+=words(run[e]);ns+=sentenceCount(run[e]);if(e>k&&w>145)break;
          const n=e-k+1;
          let cost=(w<35?(35-w)*.35:w>105?(w-105)*.20:0)+(ns<2?28:0)+(n===1&&ns===1?12:0)+Math.abs(w-67)*.035;
          if(e+1<len){const t=plain(run[e+1]);if(/^(?:However|Nevertheless|In contrast|By contrast|For (?:a|the|contemporary|furniture)|The (?:next|second|third|first) |Another |In (?:19|20)\d{2}\b|Today,|Yet |Although )/i.test(t))cost-=3;}
          if(k>0&&/^(?:This|These|That|It|He|She|His|Her|Their|They|The result|The resulting)\b/.test(plain(run[k])))cost+=2;
          if(n===1&&ns>=2&&w>=45)cost-=2;
          if(cost+dp[e+1]<dp[k]){dp[k]=cost+dp[e+1];next[k]=e+1}
        }
      }
      let k=0,after=[];
      while(k<len){const e=next[k]||k+1,part=run.slice(k,e);out.push("<p>"+part.join(" ")+"</p>");after.push(part.reduce((n,x)=>n+sentenceCount(x),0));if(e-k>1){merged+=e-k-1;groups++}k=e}
      afterRuns.push(after);i=j
    }return out.join("")
  }
  function run(m){const a=[...m.matchAll(/<p>((?:(?!<\/?p\b)[\s\S])*?)<\/p>/g)].map(x=>x[1]);let out=[],start=0;
    for(let i=0;i<a.length;i++){
      if(!/:\s*$/.test(plain(a[i]))&&!/^[•●▪◦]\s*/.test(plain(a[i])))continue;
      let first=/^[•●▪◦]\s*/.test(plain(a[i]))?i:i+1,j=first;
      while(j<a.length&&listItem(a[j])&&(!/^[•●▪◦]\s*/.test(plain(a[first]))||/^[•●▪◦]\s*/.test(plain(a[j]))))j++;
      if(j-first<3)continue;
      if(/^(?:Conventional development|Collaborative development)$/i.test(plain(a[first])))continue;
      // Explicitly introduced short items only. Preserve original text (including bullet glyphs).
      out.push(groupProse(a.slice(start,first)));out.push('<ul class="research-list">'+a.slice(first,j).map(x=>"<li>"+x.replace(/^[•●▪◦]\s*/,"")+"</li>").join("")+"</ul>");lists++;items+=j-first;start=j;i=j-1
    }
    out.push(groupProse(a.slice(start)));return out.join("")
  }
  // Table cells, figures, and existing structured lists are outside the editorial paragraph pass.
  const protectedRe=/(<(?:table|figure|ul|ol|pre|blockquote|script|style)\b[^>]*>[\s\S]*?<\/(?:table|figure|ul|ol|pre|blockquote|script|style)>)/gi;
  const result=html.split(protectedRe).map((s,i)=>i%2?s:s.replace(/(?:<p>(?:(?!<\/?p\b)[\s\S])*?<\/p>\s*){2,}/g,run)).join("");
  const chains=a=>a.reduce((n,r)=>n+r.slice(1).filter((x,i)=>x===1&&r[i]===1).length,0);
  return {html:result,stats:{merged,groups,lists,items,adjacentSingleSentenceBefore:chains(beforeRuns),adjacentSingleSentenceAfter:chains(afterRuns)}}
}
