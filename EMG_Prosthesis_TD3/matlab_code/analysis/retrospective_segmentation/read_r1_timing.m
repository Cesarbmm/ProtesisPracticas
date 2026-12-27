function read_r1_timing()
% Post-freeze only. Preserve logged clocks and withhold target values.
work=getenv('MYO_R1_TIMING');
jobs=jsondecode(fileread(fullfile(work,'jobs.json')));
fid=fopen(fullfile(work,'timing.jsonl'),'w','n','UTF-8');
assert(fid>=0);
cleanup=onCleanup(@() fclose(fid));
for i=1:numel(jobs)
    d=load(jobs(i).path,'trial');
    t=d.trial;
    e=t.target_events;
    r=struct('id',jobs(i).id,'source',t.source_time_emg,'host_start',t.trial_start_source_time, ...
        'event_time',e.source_time,'event_phase',string(e.phase),'reference',string(t.reference_source), ...
        'physical_aperture',logical(t.measured_aperture_available) || ~isempty(t.measured_aperture));
    fprintf(fid,'%s\n',jsonencode(r));
end
end
