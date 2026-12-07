import { badge,button,call,el,input,label,message,number,panel,row,table } from './class-controls.js';

export function captureIndex(root,context) {
  const search=input('search','',{maxlength:72,placeholder:'片名、机位、教室'});
  const tag=input('text','',{maxlength:32,placeholder:'例如 rehearsal'});
  const result=el('div');
  const active=el('div');
  const note=el('p',null,{role:'status'});
  const form=el('form');
  const launch=el('button','查找源片',{type:'submit',class:'primary'});
  const showAll=button('清除筛选',()=>{
    search.value='';
    tag.value='';
    load();
  });
  form.append(row(label('搜索档案',search),label('词汇标签',tag),launch,showAll));
  root.replaceChildren(panel('已导入的源片',form,note,result),active);
  let seen=context.catalog;
  let selected=context.clipId??seen[0]?.id;
  let run=0;
  let details=0;
  function draw() {
    const entries=seen.map(item=>{
      const title=item.labels?.title??'未命名 '+item.id.slice(0,8);
      return [button(title,()=>open(item.id),item.id===selected?'active':''),item.labels?.room,item.labels?.camera,
        item.labels?.tags.join('、')||'—',item.frames,item.duration,item.observations,
        button('质量检查',()=>context.jump('timeline',item.id))];
    });
    result.replaceChildren(table(['片名','录制区域','机位','标签','帧数','长度 ms','备注','操作'],entries,'当前条件没有源片。'));
  }
  async function load() {
    const turn=++run;
    launch.disabled=true;
    const query=new URLSearchParams({q:search.value.trim(),tag:tag.value.trim()});
    try {
      const fresh=await call('/clips?'+query);
      if(turn!==run||!context.alive())return;
      seen=fresh.rows;
      draw();
      message(note,'找到 '+seen.length+' 段源片。');
    }catch(error){if(turn===run&&context.alive())message(note,error.message,true);}
    finally{if(turn===run)launch.disabled=false;}
  }
  async function open(identity) {
    selected=identity;
    draw();
    const trial=++details;
    try {
      const base='/clips/'+identity;
      const {labels}=await call(base+'/labels');
      if(trial!==details||!context.alive())return;
      const current=labels??{title:'',room:'',camera:'',tags:[],remarks:''};
      const title=input('text',current.title,{required:'',maxlength:68,placeholder:'输入课堂片名'});
      const room=input('text',current.room,{maxlength:57});
      const camera=input('text',current.camera,{maxlength:52});
      const tags=input('text',current.tags.join(', '),{maxlength:210,placeholder:'多个标签以逗号隔开'});
      const remarks=input('text',current.remarks,{maxlength:130});
      const left=el('form');
      const save=el('button','保存源片标签',{type:'submit',class:'primary'});
      const notice=el('p',null,{role:'status'});
      left.append(row(label('课堂片名',title),label('录制区域',room),label('机位描述',camera)),
        row(label('检索标签',tags),label('补充说明',remarks),save));
      left.addEventListener('submit',async event=>{
        event.preventDefault();
        save.disabled=true;
        try {
          const values=tags.value.split(/[,，]/).map(item=>item.trim()).filter(Boolean);
          await call(base+'/labels',{title:title.value,room:room.value,camera:camera.value,tags:values,remarks:remarks.value});
          if(!context.alive()||trial!==details)return;
          await context.updateCatalog();
          await load();
          message(notice,'源片课堂标签已保存。');
        } catch(error){if(context.alive()&&trial===details)message(notice,error.message,true);}
        finally{save.disabled=false;}
      });
      const found=seen.find(item=>item.id===identity);
      const stat=found?row(badge('纳入帧数',found.frames),badge('源片时长',number(found.duration)+' ms'),
        badge('课堂备注',found.observations)):el('div');
      active.replaceChildren(panel('当前源片标签',stat,left,notice,row(
        button('查看录制质量',()=>context.jump('timeline',identity)),
        button('使用定量观察卡',()=>context.jump('observe',identity)))));
    }catch(error){if(trial===details&&context.alive())message(note,error.message,true);}
  }
  form.addEventListener('submit',event=>{event.preventDefault();load();});
  draw();
  if(selected)open(selected);
}
