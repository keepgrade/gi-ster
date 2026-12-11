// GI STER — shared header, mobile menu, footer and mock forms
(function(){
  const PAGES=[
    ['index.html','HOME','처음으로'],
    ['story.html','STORY','왜 GI STER인가'],
    ['shop.html','SHOP','THE MAT KIT와 컬렉션'],
    ['journal.html','JOURNAL','수련자의 루틴과 이야기'],
    ['community.html','COMMUNITY','승급, 체험단, 도장 파트너'],
  ];
  const here=(location.pathname.split('/').pop()||'index.html');
  const cur=f=>f===here?' aria-current="page"':'';

  // header
  const header=document.querySelector('[data-site-header]');
  if(header){
    header.classList.add('site-header');
    header.innerHTML=`<a class="logo" href="index.html">GI STER</a>
      <nav class="site-nav" aria-label="주 메뉴">${PAGES.map(([f,l])=>`<a href="${f}"${cur(f)}>${l}</a>`).join('')}</nav>
      <button class="menu-btn" type="button" aria-expanded="false" aria-controls="menu-overlay">MENU</button>`;
  }
  // mobile overlay menu
  const ov=document.createElement('div');
  ov.className='menu-overlay'; ov.id='menu-overlay';
  ov.innerHTML=`<div class="top"><a class="logo" href="index.html">GI STER</a><button class="menu-btn" type="button" style="display:block">CLOSE</button></div>
    <nav aria-label="모바일 메뉴">${PAGES.map(([f,l,d])=>`<a href="${f}"${cur(f)}>${l}<small>${d}</small></a>`).join('')}</nav>`;
  document.body.appendChild(ov);
  document.querySelectorAll('.menu-btn').forEach(b=>b.addEventListener('click',()=>{
    const open=!ov.classList.contains('open'); ov.classList.toggle('open',open);
    document.querySelectorAll('[aria-controls="menu-overlay"]').forEach(x=>x.setAttribute('aria-expanded',open));
    document.body.style.overflow=open?'hidden':'';
  }));

  // footer
  const footer=document.querySelector('[data-site-footer]');
  if(footer){
    footer.classList.add('site-footer');
    footer.innerHTML=`<div><div class="logo">GI STER</div>매트 위에서는 치열하게, 매트 밖에서는 단정하게.<br>EST. FOR THE DISCIPLINED MAN</div>
      <div class="fnav">${PAGES.map(([f,l])=>`<a href="${f}">${l}</a>`).join('')}</div>
      <div>Homepage draft v0.2 · 시안용 페이지<br>입력값은 어디에도 전송되지 않아요.<br>사진: Pixabay (무드 참고용)</div>`;
  }

  // mock forms: never send anything
  document.querySelectorAll('form[data-mock]').forEach(f=>f.addEventListener('submit',e=>{
    e.preventDefault();
    const m=f.querySelector('.form-msg')||f.nextElementSibling;
    if(m) m.textContent=f.dataset.mock||'시안 페이지라 실제로 전송되지 않아요.';
  }));

  // filters: [data-filter-group] buttons toggle [data-cat] items
  document.querySelectorAll('[data-filter-group]').forEach(g=>{
    const target=document.querySelector(g.dataset.filterGroup);
    g.addEventListener('click',e=>{
      const b=e.target.closest('button[data-filter]'); if(!b) return;
      g.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));
      const v=b.dataset.filter;
      target.querySelectorAll('[data-cat]').forEach(it=>{it.hidden=!(v==='all'||it.dataset.cat.split(' ').includes(v));});
    });
  });
})();
