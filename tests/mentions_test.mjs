import assert from 'node:assert/strict';
import {planGroupMentions, verifyGroupMentionMembers} from '../src/mentions.mjs';
const quote={uidFrom:'101',sender_name:'Quỳnh',direction:'inbound'};
const explicit={uid:'202',name:'Thạch'};
let p=planGroupMentions({kind:'group',text:'Cảm ơn anh',auto:true,quote,ownId:'999'});
assert.equal(p.text,'@Quỳnh Cảm ơn anh');
assert.deepEqual(p.sdkMentions,[{uid:'101',pos:0,len:6}]);
assert.deepEqual(p.entries,[{uid:'101',name:'Quỳnh'}]);
assert.deepEqual(planGroupMentions({kind:'group',text:p.text,auto:true,mentions:p.entries,quote}).sdkMentions,p.sdkMentions);
p=planGroupMentions({kind:'group',text:'👋 @Thạch ơi, cảm ơn @Quỳnh!',auto:true,mentions:[explicit],quote});
assert.deepEqual(p.sdkMentions,[{uid:'202',pos:3,len:6},{uid:'101',pos:21,len:6}]);
for (const span of p.sdkMentions) assert.equal(p.text.slice(span.pos,span.pos+span.len),'@'+p.entries.find(x=>x.uid===span.uid).name);
for(const args of [
 {kind:'direct',text:'@Thạch',mentions:[explicit]},
 {kind:'group',text:'abc',auto:true},
 {kind:'group',text:'abc',auto:true,quote:{...quote,direction:'outbound'}},
 {kind:'group',text:'abc',auto:true,quote:{...quote,recalled:true}},
 {kind:'group',text:'@All',mentions:[{uid:'-1',name:'All'}]},
 {kind:'group',text:'@Thạch',mentions:[explicit],ownId:'202'},
 {kind:'group',text:'@Thạch @Thạch',mentions:[explicit]},
 {kind:'group',text:'@ThạchLong',mentions:[explicit]},
 {kind:'group',text:'@Thạch',mentions:[explicit,{uid:'303',name:'Thạch'}]},
 {kind:'group',text:'@Thạch',mentions:[explicit,{uid:'202',name:'Different'}]},
 {kind:'group',text:'@Thạch',mentions:['202']},
])assert.throws(()=>planGroupMentions(args));
const api={
 getGroupInfo:async ids=>({gridInfoMap:{[ids[0]]:{groupId:ids[0],memVerList:['101_0','202_0']}}}),
 getGroupMembersInfo:async ()=>({profiles:{101:{id:'101',displayName:'Quỳnh'},202:{id:'202',zaloName:'Thạch'}}})
};
await verifyGroupMentionMembers(api,'group1',p.entries,quote);
await assert.rejects(()=>verifyGroupMentionMembers(api,'group1',[{uid:'303',name:'X'}],null));
await assert.rejects(()=>verifyGroupMentionMembers(api,'group1',[{uid:'202',name:'Quỳnh'}],quote));
await assert.rejects(()=>verifyGroupMentionMembers({},'group1',p.entries,quote));
console.log('Structured mentions planner & membership (mock): PASS');
