function inspect_phase0(jobsFile, outputFile)
% Sólo lee rutas previamente seleccionadas. La salida intermedia es privada.
jobs=jsondecode(fileread(jobsFile));
fid=fopen(outputFile,'w','n','UTF-8'); assert(fid>=0);
cleanup=onCleanup(@() fclose(fid));
for k=1:numel(jobs)
    j=jobs(k); r=struct('file_id',j.file_id,'readable',false);
    try
        if strcmp(j.role,'protocol')
            p=readtable(j.path,TextType="string");
            r.readable=true;
            m=jsondecode(fileread(fullfile(fileparts(j.path),'metadata.json')));
            reference=buildMyoOfficialProtocol(m.random_seed);
            r.contract=canonical(@() validateMyoPilot2Protocol(p));
            r.seed_replay=isequal(height(reference),height(p));
            for field=string(reference.Properties.VariableNames)
                if ~ismember(field,p.Properties.VariableNames) || ~sameColumn(reference.(field),p.(field))
                    r.seed_replay=false;
                end
            end
        elseif strcmp(j.role,'precheck')
            data=load(j.path,'qualityReport','qualityPacket'); r.readable=true;
            r.quality=metrics(data.qualityReport);
            r.packet_agrees=size(data.qualityPacket.emg_raw,1)==data.qualityReport.sample_count && size(data.qualityPacket.emg_raw,2)==8;
        else
            data=load(j.path,'trial'); r.readable=true;
            if ~isfield(data,'trial') || ~isstruct(data.trial) || ~isscalar(data.trial)
                r.error='TRIAL_STRUCTURE';
            else
                t=data.trial; r.canonical=canonical(@() validateMyoTrial(t));
                fields=["trial_id","protocol_index","schema_version","status","direction","condition","condition_id","movement_level","block_id","randomized_order","arm_posture_id","repetition","target_start","target_end","sample_count","duration","actual_emg_fs","actual_imu_fs","outside_stimulus_clock_samples"];
                for field=fields
                    if isfield(t,field), r.(field)=t.(field); end
                end
                r.identity=strcmp(t.participant_id,j.pid) && strcmp(t.session_id,j.sid) && strcmp(t.session_uuid,j.uuid) && strcmp(t.placement_id,j.placement);
                r.source=strcmpi(t.source_info.source,'MYOMEX') && t.source_info.scientific_data;
                r.sample_count=size(t.emg_raw,1); r.imu_samples=numel(t.time_imu);
                r.count_agrees=r.sample_count==t.sample_count;
                r.emg_type=class(t.emg_raw);
                r.emg_layout=isa(t.emg_raw,'double') && ismatrix(t.emg_raw) && size(t.emg_raw,2)==8;
                r.numeric=true;
                for field=["emg_raw","quat","accel","gyro","pose_aux"]
                    a=t.(field); r.numeric=r.numeric && isnumeric(a) && isreal(a) && all(isfinite(a),'all');
                end
                r.clocks=true; r.arrival=true; r.clock_anchor=true;
                for suffix=["emg","imu"]
                    a=t.("time_"+suffix); b=t.("source_time_"+suffix); c=t.("arrival_time_"+suffix);
                    r.clocks=r.clocks && iscolumn(a) && iscolumn(b) && all(isfinite([a(:);b(:)])) && all(diff(a)>0) && all(diff(b)>0);
                    r.arrival=r.arrival && numel(c)==numel(a) && all(isfinite(c)) && all(diff(c)>=0);
                    r.clock_anchor=r.clock_anchor && isequal(a,b-t.trial_start_source_time);
                    estimated=NaN;
                    if numel(a)>=2 && a(end)>a(1), estimated=(numel(a)-1)/(a(end)-a(1)); end
                    r.("rate_"+suffix)=isequaln(estimated,t.("actual_"+suffix+"_fs"));
                end
                outside=~isfinite(t.time_emg) | t.time_emg < -1e-9 | t.time_emg>t.duration+1e-9;
                r.outside_agrees=isequal(outside,t.phase=="OUTSIDE_STIMULUS_CLOCK") && all(isnan(t.target_aperture(outside))) && nnz(outside)==t.outside_stimulus_clock_samples;
                phases=["PREPARE","MOVE","HOLD","RELEASE","REST","OUTSIDE_STIMULUS_CLOCK"];
                for ph=phases, r.("n_"+ph)=sum(t.phase==ph); end
                r.protocol=t.protocol;
                r.quality=metrics(t.quality);
                r.protocol_sha256=t.protocol_sha256;
                r.code_sha_agrees=isequal(string({t.acquisition_code_hashes.sha256}),string({j.code_hashes.sha256})) && isequal(string({t.acquisition_code_hashes.file}),string({j.code_hashes.file}));
                r.measured_empty=isempty(t.measured_aperture) && ~t.measured_aperture_available;
            end
        end
    catch ex
        r.error=ex.identifier;
        if isempty(r.error), r.error='MATLAB_UNCLASSIFIED'; end
    end
    fprintf(fid,'%s\n',jsonencode(r));
end
end

function value=canonical(operation)
try
    operation(); value="PASS";
catch ex
    value=string(ex.identifier);
    if strlength(value)==0, value="MATLAB_UNCLASSIFIED"; end
end
end

function yes=sameColumn(a,b)
if isnumeric(a) || islogical(a)
    if ~(isnumeric(b)||islogical(b)), b=str2double(b); end
    yes=isequaln(double(a),double(b));
else
    yes=isequal(string(a),string(b));
end
end

function v=metrics(q)
v=struct;
for field=["sample_count","warning_count","warnings","flat_channels","clipping_fraction","identical_consecutive_row_fraction","wall_sample_rate","actual_emg_fs"]
    if isfield(q,field), v.(field)=q.(field); end
end
end
