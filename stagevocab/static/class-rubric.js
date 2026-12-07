import { badge,button,call,download,edit,el,idFor,input,label,list,message,number,panel,row,table } from './class-controls.js';
import { frameSheet } from './class-portraits.js';

function checksRows(checks,demo,options,repaint) {
  return checks.map((item,index)=>{
    const name=edit(item,'name',item.id+' 观察名',{limit:62,inline:true});
    const metric=edit(item,'metric',item.id+' 指标',{options:Object.entries(demo.metrics),inline:true});
    const phase=edit(item,'phase',item.id+' 阶段',{options:options,inline:true});
    const lo=edit(item,'lower',item.id+' 最小读数',{type:'number',step:.05,min:-1000,max:1000,inline:true});
    const hi=edit(item,'upper',item.id+' 最大读数',{type:'number',step:.05,min:-1000,max:1000,inline:true});
    return [name,phase,metric,lo,hi,button('移除 '+item.id,()=>{checks.splice(index,1);repaint();})];
  });
}

export async function observationDesk(root,context) {
  const base='/clips/'+context.clipId;
  const [clip,saved]=await Promise.all([context.clip(),call('/rubrics')]);
  if(!context.alive())return;
  const options=context.defaults.phases.map(value=>[value,value]);
  let drafts=structuredClone(context.defaults.rubric);
  let version=0,currentId='';
  const editor=el('div'),result=el('div'),pictures=el('div'),savedPicker=el('div');
  const title=input('text',drafts.name,{maxlength:70,required:''});
  const key=input('text','',{maxlength:32,placeholder:'示例 observation-one'});
  const note=el('p',null,{role:'status'});
  const rows=el('div');
  const go=el('button','核对观察卡',{type:'submit',class:'primary'});
  const container=el('form');
  const pick=list(saved.rows.map(item=>[item.id,item.name]));
  const recall=button('读取观察卡',async()=>{
    try {
      const identity=pick.value;
      if(!identity)return;
      const selected=await call('/rubrics/'+encodeURIComponent(identity));
      if(!context.alive())return;
      drafts=selected.data;
      version=selected.version;
      currentId=selected.id;
      title.value=drafts.name;
      key.value=selected.id;
      repaint();
      result.replaceChildren();
      pictures.replaceChildren();
      message(note,'已读取第 '+version+' 版观察卡。');
    }catch(error){if(context.alive())message(note,error.message,true);}
  });
  const save=button('保存观察卡',async()=>{
    if(!key.value.trim())return message(note,'输入观察卡编号。',true);
    save.disabled=true;
    try {
      const id=key.value.trim();
      const stored=await call('/rubrics',{id,version:id===currentId?version:0,data:collect()});
      if(!context.alive())return;
      currentId=stored.id;
      version=stored.version;
      const info=await call('/rubrics');
      if(!context.alive())return;
      refreshPicker(info.rows,stored.id);
      message(note,'观察卡已保存为第 '+version+' 版。');
    }catch(error){if(context.alive())message(note,error.message,true);}
    finally{save.disabled=false;}
  });
  const add=button('添加观察项',()=>{
    const checks=drafts.checks;
    if(checks.length===35)return;
    checks.push({id:idFor('item-',checks),name:'新增观察',metric:'right_height',phase:'主动作',lower:0,upper:.5});
    repaint();
  });
  function repaint() {
    rows.replaceChildren(table(['观察项','阶段','指标','下限','上限','操作'],
      checksRows(drafts.checks,context.defaults,options,repaint)));
  }
  function collect(){return {...drafts,name:title.value};}
  function refreshPicker(items,active) {
    pick.replaceChildren(...items.map(item=>el('option',item.name+' · '+item.id,{value:item.id})));
    if(active)pick.value=active;
    recall.disabled=!items.length;
  }
  function show(view) {
    result.replaceChildren(row(badge('原片来源',view.id.slice(0,10)+'…'),badge('观察项数',view.checks.length),badge('超出这个范围',view.outside)),
      table(['观察项','阶段','读数','下限','上限','检查结果','源片帧围'],view.checks.map(item=>[
        item.name,item.phase,number(item.value,5),number(item.lower),number(item.upper),item.assessment,
        button((item.range[0]+1)+'–'+item.range[1],()=>{
          const [start,stop]=item.range;
          const middle=Math.floor((start+stop-1)/2);
          pictures.replaceChildren(el('p',item.label+' · '+item.start_at+'–'+item.end_at+' ms'),
            frameSheet(clip,[...new Set([start,middle,stop-1])]));
        }),
      ])));
  }
  const exportView=button('下载定量观察单',async()=>{
    exportView.disabled=true;
    try {
      const result=await call(base+'/observe-print',collect(),'blob');
      if(context.alive())download(result,'stagevocab-observations.html');
    }catch(error){if(context.alive())message(note,error.message,true);}
    finally{exportView.disabled=false;}
  });
  container.append(row(label('观察卡标题',title),label('观察卡编号',key),save),
    row(add,go,exportView),rows,note);
  let generation=0;
  container.addEventListener('submit',async event=>{
    event.preventDefault();
    const turn=++generation;
    go.disabled=true;
    try {
      const inspected=await call(base+'/observe',collect());
      if(turn!==generation||!context.alive())return;
      pictures.replaceChildren();
      show(inspected);
      message(note,'检查结果来自原片已有的阶段和实际指标。');
    }catch(error){if(turn===generation&&context.alive())message(note,error.message,true);}
    finally{go.disabled=false;}
  });
  refreshPicker(saved.rows);
  root.replaceChildren(panel('课堂动作定量观察',row(label('已有观察卡',pick),recall),container),
    panel('观察结果',result,pictures));
  repaint();
  container.requestSubmit(go);
}
