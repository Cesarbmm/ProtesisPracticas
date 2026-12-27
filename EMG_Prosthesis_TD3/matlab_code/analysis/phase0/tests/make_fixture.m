function make_fixture()
% Exclusivo de las pruebas. La ruta de destino es un temporal creado por unittest.
s=getenv('PHASE0_FIXTURE'); assert(isfile(fullfile(s,'fixture_only.flag')));
p=buildMyoOfficialProtocol(7); writetable(p,fullfile(s,'protocol.csv'));
m=jsondecode(fileread(fullfile(s,'metadata.json')));
m.protocol_sha256=char(myoFileSHA256(fullfile(s,'protocol.csv')));
m.randomized_order=table2struct(p(p.condition=="MOVEMENT",{'block_id','randomized_order','condition_id','direction','movement_level','repetition'}));
myoWriteJSONAtomic(fullfile(s,'metadata.json'),m);
packet=emptyMyoPacket(); packet.time_emg=(0:9)'/200;
packet.emg_raw=repmat(sin((1:10)')/2,1,8); packet.arrival_emg=repmat(.05,10,1);
qualityPacket=packet; qualityReport=computeMyoQualityMetrics(packet.time_emg,packet.emg_raw,.05);
save(fullfile(s,'quality_precheck.mat'),'qualityReport','qualityPacket');
dirTrials=fullfile(s,'trials'); mkdir(dirTrials);
row=table2struct(p(1,:));
for i=1:3
    state="COMPLETED"; if i==1, state="PAUSED_PARTIAL"; end
    trial=makeMyoTrial(m,row,packet,i,0,state,table(),.05);
    f=fullfile(dirTrials,sprintf('trial_%04d.mat',i));
    if i==3, trial=rmfield(trial,'quat'); end
    if i==2, save(f,'trial','-v7.3'); else, save(f,'trial','-v7'); end
    mr=myoManifestRow(trial,f);
    if i==1, mr.sha256=repmat('0',1,64); end
    if i==1, T=struct2table(mr,AsArray=true); else, T=[T;struct2table(mr,AsArray=true)]; end
end
mr.file="trials/trial_9999.mat"; T=[T;struct2table(mr,AsArray=true)];
writetable(T,fullfile(s,'session_manifest.csv'));
fid=fopen(fullfile(dirTrials,'trial_0004.mat'),'w'); fprintf(fid,'invalid mat'); fclose(fid);
end
