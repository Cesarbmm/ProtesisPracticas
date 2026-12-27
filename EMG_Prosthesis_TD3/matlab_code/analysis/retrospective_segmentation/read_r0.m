function read_r0()
% El intercambio privado usa el lector nativo de la Fase 1.
here = fileparts(mfilename('fullpath'));
addpath(fullfile(fileparts(here), 'phase1'));
assert(strcmp(version('-release'), '2023b'), 'R0:Release', 'Se requiere MATLAB R2023b.');
read_phase1();
work = getenv('MYO_F1_WORK');
jobs = jsondecode(fileread(fullfile(work, 'jobs.json')));
fid = fopen(fullfile(work, 'contracts.jsonl'), 'w', 'n', 'UTF-8');
assert(fid >= 0);
cleanup = onCleanup(@() fclose(fid));
fields = {'emg_raw','source_time_emg','arrival_time_emg','trial_start_source_time', ...
    'time_emg','phase','target_events','trial_id','protocol_index','schema_version'};
for k = 1:numel(jobs)
    j = jobs(k);
    loaded = load(j.path, 'trial');
    t = loaded.trial;
    assert(isscalar(t) && all(isfield(t,fields)));
    raw = t.emg_raw;
    n = size(raw,1);
    assert(isa(raw,'double') && isreal(raw) && isequal(size(raw),[n,8]));
    for key = {'source_time_emg','arrival_time_emg','time_emg','phase'}
        assert(isequal(size(t.(key{1})),[n,1]));
    end
    assert(isscalar(t.trial_start_source_time) && istable(t.target_events));
    assert(all(ismember({'source_time','trial_time','target','phase'},t.target_events.Properties.VariableNames)));
    assert(isequal(t.time_emg,t.source_time_emg-t.trial_start_source_time));
    assert(n == t.sample_count);
    digest = java.security.MessageDigest.getInstance('SHA-256');
    digest.update(typecast(reshape(raw.',[],1),'int8'));
    hex = lower(reshape(dec2hex(typecast(digest.digest(),'uint8'),2).',1,[]));
    record = struct('id',j.id,'schema',t.schema_version,'trial_id',t.trial_id, ...
        'protocol_index',t.protocol_index,'samples',n,'events',height(t.target_events), ...
        'status',t.status,'raw_sha256',hex);
    fprintf(fid,'%s\n',jsonencode(record));
end
end
