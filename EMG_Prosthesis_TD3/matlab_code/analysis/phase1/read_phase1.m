function read_phase1()
% Copia temporal local en formato numérico. Ningún objeto ni ruta en la salida pública.
work=getenv('MYO_F1_WORK'); jobs=jsondecode(fileread(fullfile(work,'jobs.json')));
f=fopen(fullfile(work,'numeric.bin'),'w','ieee-le'); assert(f>=0); c=onCleanup(@()fclose(f));
idx=fopen(fullfile(work,'index.jsonl'),'w','n','UTF-8'); assert(idx>=0); ci=onCleanup(@()fclose(idx));
phases=["PREPARE","MOVE","HOLD","RELEASE","REST","OUTSIDE_STIMULUS_CLOCK"];
for k=1:numel(jobs)
    j=jobs(k); h=struct('id',j.id,'offset',ftell(f),'start',0,'duration',0,'nominal',[],'matlab',version('-release'));
    imu=zeros(0,12); events=zeros(0,3);
    if strcmp(j.role,'precheck')
        d=load(j.path,'qualityPacket'); p=d.qualityPacket;
        t=p.time_emg;
        emg=[t-t(1),t,p.arrival_emg,zeros(size(t)),p.emg_raw];
    else
        d=load(j.path,'trial'); t=d.trial; h.start=t.trial_start_source_time; h.duration=t.duration;
        p=t.protocol;
        h.nominal=[p.prepare_s,p.move_s,p.hold_s,p.release_s,p.duration_s];
        [ok,ph]=ismember(t.phase,phases); assert(all(ok));
        emg=[t.time_emg,t.source_time_emg,t.arrival_time_emg,ph,t.emg_raw];
        e=t.target_events;
        [ok,ep]=ismember(e.phase,phases); assert(all(ok));
        events=[e.trial_time,e.source_time,ep];
        imu=[t.time_imu,t.source_time_imu,t.quat,t.gyro,t.accel];
    end
    h.n=size(emg,1); h.k=size(imu,1); h.events=size(events,1);
    assert(size(emg,2)==12 && size(imu,2)==12);
    fwrite(f,emg','double'); fwrite(f,imu','double'); fwrite(f,events','double');
    fprintf(idx,'%s\n',jsonencode(h));
end
end
