const list=document.getElementById('list');
async function load(q=''){const r=await fetch(q?'/api/search?q='+encodeURIComponent(q):'/api/products');const d=await r.json();
list.innerHTML=d.map(p=>`<li>${p.name} — ${p.price} грн</li>`).join('')||'<li>Нічого не знайдено</li>';}
if(list){load();document.getElementById('q').oninput=e=>load(e.target.value);}
const f=document.getElementById('order');if(f)f.onsubmit=async e=>{e.preventDefault();const r=await fetch('/api/order',{method:'POST',body:'{}'});
document.getElementById('res').textContent=r.ok?'Дякуємо! Заявку прийнято.':'Помилка, спробуйте пізніше.';};
