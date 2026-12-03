const $=id=>document.getElementById(id), esc=s=>String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function read(k,d){try{return JSON.parse(localStorage.getItem(k))??d}catch{return d}}
let profile=read('profile',{education:'D3',major:'Teknik Informasi',age:32,location:'Semarang, Salatiga'}),fav=new Set(read('favorites',[])),data=null,tab='Formasi',query='',edu='',loc='';
const tabs=['Formasi','Rekomendasi','Favorit','Pengumuman','Jadwal','Sumber','Profil'];
const snapshotDate = new Intl.DateTimeFormat('id-ID', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Jakarta'
});
const norm=s=>String(s||'').toLowerCase().trim();
function match(f){if(norm(f.education)!==norm(profile.education))return false;return f.major.split(/[;|]/).some(x=>norm(x)===norm(profile.major))&&(!f.min_age||profile.age>=f.min_age)&&(!f.max_age||profile.age<=f.max_age)}
function priority(f){return profile.location.split(',').some(x=>x.trim()&&norm(f.location).includes(norm(x)))}
function link(u){try{const p=new URL(u);return p.protocol==='https:'&&p.hostname.endsWith('.go.id')?esc(u):'#'}catch{return '#'}}
function render(){ $('nav').innerHTML=tabs.map(t=>`<button class="${tab===t?'active':''}" data-tab="${t}">${t}</button>`).join('');$('count').textContent=fav.size;const v=$('view');if(tab==='Profil'){v.innerHTML=`<article><h2>Profil lokal perangkat</h2><form id="profile">${Object.entries({education:'Jenjang',major:'Jurusan persis pada ijazah',age:'Usia',location:'Prioritas kota (pisahkan koma)'}).map(([k,t])=>`<label>${t}<input name="${k}" ${k==='age'?'type="number" min="1" max="100"':''} required value="${esc(profile[k])}"></label>`).join('')}<button>Simpan profil</button></form></article>`;$('profile').onsubmit=e=>{e.preventDefault();profile=Object.fromEntries(new FormData(e.target));profile.age=Number(profile.age);localStorage.setItem('profile',JSON.stringify(profile));tab='Rekomendasi';render()};return}if(!data){v.textContent='Data belum tersedia.';return}if(tab==='Sumber'){v.innerHTML=data.sources.map(s=>{let l=data.sync_log.find(x=>x.source===s.name);return `<article><a href="${link(s.url)}">${esc(s.name)}</a><p>${s.enabled?'Collector tersedia':'Integrasi belum aktif'}</p><small>${esc(l?l.status+' · Pemeriksaan '+l.checked_at+' · Sukses terakhir '+(l.last_success_at||'Belum tersedia')+' · '+(l.reason||''):'Belum disinkronkan')}</small></article>`}).join('');return}if(tab==='Pengumuman'){v.innerHTML=data.announcements.map(a=>`<article><a href="${link(a.url)}">${esc(a.title)}</a><p>${esc(a.source)} · ditemukan ${esc(a.fetched_at)}</p><small>Terdeteksi otomatis — perlu diperiksa.</small><p>Publikasi: ${esc(a.published_at||'Belum tersedia')}</p>${(data.documents||[]).filter(d=>d.url===a.url||(data.attachments||[]).some(x=>x.announcement_id===a.id&&x.document_id===d.id)).map(d=>`<p><a href="${link(d.url)}">Dokumen resmi</a> · Versi ${esc(d.version)} · Diperiksa ${esc(d.fetched_at)}</p>`).join('')}</article>`).join('')||'<article>Belum ada pengumuman terdeteksi.</article>';return}if(tab==='Jadwal'){v.innerHTML=data.formations.filter(f=>f.deadline).sort((a,b)=>a.deadline.localeCompare(b.deadline)).map(f=>`<article>${esc(f.deadline)} · ${esc(f.agency)} · ${esc(f.job)} <a href="${link(f.source_url)}">Sumber</a></article>`).join('')||'<article>Belum ada jadwal terverifikasi yang diimpor.</article>';return}let rows=data.formations.filter(f=>(tab!=='Favorit'||fav.has(f.id))&&(tab!=='Rekomendasi'||match(f))&&norm([f.job,f.agency,f.major].join(' ')).includes(norm(query))&&norm(f.education).includes(norm(edu))&&norm(f.location).includes(norm(loc))).sort((a,b)=>Number(priority(b))-Number(priority(a)));v.innerHTML=`<div class="filters"><input id="q" placeholder="Cari jabatan / instansi" value="${esc(query)}"><input id="edu" placeholder="Jenjang" value="${esc(edu)}"><input id="loc" placeholder="Lokasi" value="${esc(loc)}"><button id="apply">Cari</button><button id="export">Ekspor CSV</button></div><p>${rows.length} entri · ${tab==='Rekomendasi'?'Kecocokan awal, bukan jaminan kelayakan.':''}</p>`+ (rows.map(f=>`<article><strong>${esc(f.job)}</strong><p>${esc(f.agency)} · ${esc(f.location)}</p><p>${esc(f.education)} · ${esc(f.major)} · Kuota: ${esc(f.quota ?? 'Belum tersedia')}</p><p>Batas daftar: ${esc(f.deadline)} · ${match(f)?'Cocok awal':'Perlu cek kualifikasi'}</p><a href="${link(f.source_url)}">Dokumen resmi</a> · Hal. ${esc(f.document_page)}<p><button data-fav="${esc(f.id)}">${fav.has(f.id)?'★ Tersimpan':'☆ Simpan'}</button></p></article>`).join('')||'<article>Belum ada formasi yang cocok atau data resmi belum diimpor.</article>');$('apply').onclick=()=>{query=$('q').value;edu=$('edu').value;loc=$('loc').value;render()};$('export').onclick=()=>{const keys=['agency','job','education','major','location','quota','deadline','source_url'];const cell=x=>'"'+String(x??'').replace(/^[=+\-@\t\r]/,"'$&").replaceAll('"','""')+'"';const url=URL.createObjectURL(new Blob(['\ufeff'+[keys.join(','),...rows.map(r=>keys.map(k=>cell(r[k])).join(','))].join('\n')],{type:'text/csv'}));const a=document.createElement('a');a.href=url;a.download='formasi.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}}
document.addEventListener('click',e=>{if(e.target.dataset.tab){tab=e.target.dataset.tab;render()}if(e.target.dataset.fav){const id=e.target.dataset.fav;fav.has(id)?fav.delete(id):fav.add(id);localStorage.setItem('favorites',JSON.stringify([...fav]));render()}});
async function load() {
  try {
    const response = await fetch('/api/data', {cache: 'no-cache'});
    if (!response.ok) throw new Error('Data tidak tersedia');
    data = await response.json();
    const status = [];
    if (response.headers.has('X-Offline')) status.push('Offline — salinan tersimpan.');
    status.push(data.formations.length ? 'Data formasi berasal dari impor dokumen oleh pengelola.' : 'Data belum diimpor.');
    status.push('Snapshot ' + snapshotDate.format(new Date(data.exported_at)) + ' WIB.');
    $('status').textContent = status.join(' ');
    $('total').textContent = data.formations.length;
    const quotasKnown = data.formations.length && data.formations.every(row => row.quota != null);
    $('quota').textContent = quotasKnown ? data.formations.reduce((sum, row) => sum + row.quota, 0) : 'Belum tersedia';
  } catch {
    $('status').textContent = data ? 'Pembaruan gagal. Menampilkan data terakhir.' : 'Data belum tersedia.';
  }
  render();
}
load();
setInterval(load, 300000);
if('serviceWorker'in navigator)navigator.serviceWorker.register('/sw.js');let prompt;window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();prompt=e;$('install').hidden=false});$('install').onclick=async()=>{if(prompt){await prompt.prompt();prompt=null;$('install').hidden=true}};
