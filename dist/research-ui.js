function researchView(){
 const rows=Object.values(data.watch||{}).sort((a,b)=>b.date.localeCompare(a.date)||a.rule.localeCompare(b.rule));
 const body=rows.map(r=>{
   const results=data.archive[r.event]?.bouts||{};
   const result=results[r.names.join('|')]||results[[...r.names].reverse().join('|')];
   const outcome=result?.status==='void'||/draw|no contest|void/i.test(result?.method||'')?'Void':result?.winner?(result.winner===r.pick?'Won':'Lost'):'Pending';
   return '<tr>'+[r.date,r.names.join(' vs '),r.rule,r.pick,odds(r.line),when(r.recorded),outcome].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
 }).join('');
 return head('Matchup research','Historical tests and timestamped paper selections.','Research')+
 '<article class="panel stack"><h2>Contenders, styles and the price of a favorite</h2><p>Among pairs of top-10 contenders, the higher rank won 102 of 191 fights. Against takedown-oriented opponents, strikers with at least 75% prior takedown defense won 25 of 37. These are exploratory samples.</p><a href="cageside-research.html">Read the full study and scenario tables →</a></article>'+
 '<section class="panel stack"><h2>Forward paper journal</h2><p>First qualifying DraftKings observation for each rule and matchup. A fighter can appear under several rules. Pending entries settle against the archived result.</p><div class="scroll"><table><thead><tr>'+['Event date','Bout','Rule','Selection','Price','Recorded (ET)','Outcome'].map(v=>'<th>'+v+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table></div>'+(data.watch?'':'<p>The paper journal could not be loaded.</p>')+'</section>';
}
