export function el(type,text,attrs={}) {
  const node=document.createElement(type);
  if(text!=null)node.textContent=text;
  for(const [name,value] of Object.entries(attrs))if(value!=null)node.setAttribute(name,value);
  return node;
}

export function row(...nodes) {
  const root=el('div',null,{class:'class-controls'});
  root.append(...nodes);
  return root;
}

export function panel(title,...nodes) {
  const root=el('section',null,{class:'class-panel'});
  root.append(el('h3',title),...nodes);
  return root;
}

export function badge(title,detail) {
  const metric=el('div',null,{class:'class-metric'});
  metric.append(el('small',title),el('strong',detail));
  return metric;
}

export function button(text,run,style='') {
  const trigger=el('button',text,{type:'button',class:style});
  trigger.addEventListener('click',run);
  return trigger;
}

export function input(kind,value,attrs={}) {
  const control=el('input',null,{...attrs,type:kind});
  if(value!=null)control.value=value;
  return control;
}

export function list(options,value) {
  const pick=el('select');
  pick.append(...options.map(([key,label])=>el('option',label,{value:key})));
  if(value!=null&&options.some(([key])=>String(key)===String(value)))pick.value=value;
  return pick;
}

export function label(text,control) {
  const wrapper=el('label',text);
  wrapper.append(control);
  return wrapper;
}

export function number(value,digits=3) {
  return value==null ? '—' : Number(value.toFixed(digits)).toString();
}

export function message(place,value,error=false) {
  place.textContent=value;
  place.classList.toggle('error',error);
}

export async function call(path,body,type='json') {
  const response=await fetch('/api/classroom'+path,body===undefined?{}:{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),
  });
  if(!response.ok) {
    const error=await response.json().catch(()=>({}));
    const problem=new Error(error.error||'课堂工作台请求失败。');
    problem.status=response.status;
    throw problem;
  }
  return response[type]();
}

export function download(blob,name) {
  const url=URL.createObjectURL(blob);
  const anchor=el('a',null,{href:url,download:name});
  anchor.click();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
}

export function href(text,path,name) {
  return el('a',text,{href:'/api/classroom'+path,download:name,class:'class-download'});
}

export function table(headers,items,empty='暂无数据。') {
  if(!items.length)return el('p',empty,{class:'class-empty'});
  const wrap=el('div',null,{class:'class-table'});
  const sheet=el('table'),head=el('thead'),body=el('tbody'),cap=el('tr');
  cap.append(...headers.map(item=>el('th',item,{scope:'col'})));
  head.append(cap);
  for(const line of items) {
    const tr=el('tr');
    for(const value of line){
      const td=el('td');
      if(value instanceof Node)td.append(value);else td.textContent=value??'—';
      tr.append(td);
    }
    body.append(tr);
  }
  sheet.append(head,body);
  wrap.append(sheet);
  return wrap;
}

export function edit(source,key,caption,opts={}) {
  const field=opts.options?list(opts.options,source[key]):input(opts.type??'text',source[key],
    {maxlength:opts.limit??90,min:opts.min,max:opts.max,step:opts.step});
  field.setAttribute('aria-label',caption);
  field.addEventListener('input',()=>{source[key]=opts.type==='number'?
    Number.isFinite(field.valueAsNumber)?field.valueAsNumber:null:field.value;});
  return opts.inline?field:label(caption,field);
}

export function idFor(prefix,rows) {
  let index=1;
  const seen=new Set(rows.map(item=>item.id));
  while(seen.has(prefix+index)) index++;
  return prefix+index;
}

export function svg(tag,attributes={},title) {
  const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for(const [name,value] of Object.entries(attributes)) node.setAttribute(name,value);
  if(title!=null)node.textContent=title;
  return node;
}

export function clock(minute) {
  if(minute==null)return '—';
  return String(Math.floor(minute/60)).padStart(2,'0')+':'+String(minute%60).padStart(2,'0');
}

export function stamp(milliseconds) {
  const unit=Math.round(milliseconds/1000);
  return clock(Math.floor(unit/60))+':'+String(unit%60).padStart(2,'0');
}

export async function media(clip) {
  const response=await fetch('/api/media/'+encodeURIComponent(clip));
  if(!response.ok)throw new Error('找不到当前源片。');
  return response.json();
}
