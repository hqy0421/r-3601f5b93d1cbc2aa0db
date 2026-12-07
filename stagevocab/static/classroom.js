import { badge,button,call,el,media,message,panel,row } from './class-controls.js';
import { captureIndex } from './captures.js';
import { cameraDesk } from './class-framing.js';
import { timelineDesk } from './class-timeline.js';
import { observationDesk } from './class-rubric.js';
import { weeklyDesk } from './class-week.js';
import { outlineDesk } from './class-outline.js';

export function showClassroom(dialog,source) {
  const bar=el('header');
  const nav=el('nav',null,{'aria-label':'课堂工具'});
  const status=el('p',null,{role:'status'});
  const live=el('div',null,{class:'class-workspace'});
  const head=el('div');
  const selectedRead=el('p');
  head.append(el('h2','课堂准备'),selectedRead);
  bar.append(head,button('关闭课堂准备',()=>dialog.close()));
  const labels={
    clips:['源片档案',captureIndex], timeline:['录制质量',timelineDesk],
    observe:['定量观察卡',observationDesk], framing:['取景框核对',cameraDesk], plan:['课堂时间表',outlineDesk], week:['教室周表',weeklyDesk],
  };
  let chosen='clips',mark=0,clipId=source??null;
  let catalog=null,defaults=null;
  const tabs=new Map();
  for(const [key,[title]] of Object.entries(labels)) {
    const item=button(title,()=>{chosen=key;render();});
    item.dataset.classTool=key;
    nav.append(item);
    tabs.set(key,item);
  }
  dialog.replaceChildren(bar,nav,status,live);
  dialog.showModal();
  dialog.addEventListener('close',()=>mark++,{once:true});
  async function render() {
    const ticket=++mark;
    const scope=el('div');
    live.replaceChildren(scope);
    const alive=()=>mark===ticket&&dialog.open&&scope.isConnected;
    const say=(text,error)=>{ if(alive())message(status,text,error); };
    for(const [key,tab] of tabs)tab.setAttribute('aria-pressed',String(key===chosen));
    selectedRead.textContent=clipId?'已选源片 '+clipId.slice(0,10)+'…':'请选择已导入的源片';
    message(status,'');
    scope.append(el('p','读取工作区…'));
    try {
      if(!catalog||!defaults) {
        const [set,config]=await Promise.all([call('/clips'),call('/defaults')]);
        if(!alive())return;
        catalog=set.rows;
        defaults=config;
        if(!clipId&&catalog.length)clipId=catalog[0].id;
      }
      if(!clipId&&['timeline','observe','framing'].includes(chosen)) {
        scope.replaceChildren(panel('需要一个源片',el('p','回到教师工作台导入动作，或从源片档案选一条已导入样本。')));
        return;
      }
      function jump(key,id=clipId) {
        if(!alive())return;
        clipId=id;
        chosen=key;
        render();
      }
      const context={ alive, defaults, catalog, clipId, say, jump, async updateCatalog() {
        catalog=(await call('/clips')).rows;
      }, async clip() {
        return media(clipId);
      } };
      selectedRead.textContent=clipId?'已选源片 '+clipId.slice(0,10)+'…':'请选择已导入的源片';
      await labels[chosen][1](scope,context);
    } catch(error) {
      if(alive()) {
        scope.replaceChildren(panel('课堂工具暂时不可用',el('p',error.message)));
        say(error.message,true);
      }
    }
  }
  render();
}
