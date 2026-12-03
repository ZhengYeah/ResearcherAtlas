-- This is the ONLY published Martin source. Values never become SQL code.
-- STABLE (not IMMUTABLE): tile output depends on database contents.
CREATE OR REPLACE FUNCTION public.atlas(z integer,x integer,y integer,query_params json)
RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE AS $$
WITH params AS (
  SELECT CASE WHEN z<2 THEN 0 WHEN z<4 THEN 1 ELSE 2 END AS resolution,
    CASE WHEN coalesce(query_params->>'topics','') IN ('','all') THEN ARRAY[]::text[]
      ELSE string_to_array(left(query_params->>'topics',200),',') END AS topics,
    left(trim(coalesce(query_params->>'q','')),200) AS q,
    upper(left(coalesce(query_params->>'country',''),2)) AS country,
    left(coalesce(query_params->>'type',''),80) AS kind,
    ST_TileEnvelope(z,x,y) AS bounds
), fast_aggregates AS (
  SELECT 'cluster'::text kind,h.cell_id id,'Research cluster'::text name,
    h.scholar_count,h.paper_count,h.institution_count,
    ST_X(h.geom) lng,ST_Y(h.geom) lat,h.geom
  FROM h3_aggregates h CROSS JOIN params p
  WHERE z<6 AND p.q='' AND p.country='' AND p.kind='' AND cardinality(p.topics)<=1
    AND h.resolution=p.resolution
    AND h.topic_id=CASE WHEN cardinality(p.topics)=0 THEN 'all' ELSE p.topics[1] END
    AND h.geom && ST_Transform(ST_TileEnvelope(z,x,y,margin=>64.0/4096),4326)
), candidates AS MATERIALIZED (
  SELECT i.*,h.cell_id,h.geom AS hgeom FROM institutions i CROSS JOIN params p
  LEFT JOIN h3_cells h ON h.institution_id=i.id AND h.resolution=p.resolution
  WHERE (z>=6 OR p.q<>'' OR p.country<>'' OR p.kind<>'' OR cardinality(p.topics)>1
      OR NOT EXISTS(SELECT 1 FROM h3_aggregates))
    AND (p.country='' OR i.country_code=p.country)
    AND (p.kind='' OR i.type=p.kind)
    AND (p.q='' OR lower(concat_ws(' ',i.name,i.short_name,i.city,i.country)) LIKE
      '%' || replace(replace(replace(lower(p.q),'\','\\'),'%','\%'),'_','\_') || '%' ESCAPE '\')
    AND CASE WHEN z>=6 THEN i.geom ELSE h.geom END &&
      ST_Transform(ST_TileEnvelope(z,x,y,margin=>64.0/4096),4326)
), members AS MATERIALIZED (
  SELECT DISTINCT c.id institution_id,a.scholar_id,c.cell_id FROM candidates c
  JOIN affiliations a ON a.institution_id=c.id AND a.end_year IS NULL CROSS JOIN params p
  WHERE cardinality(p.topics)=0 OR EXISTS(
    SELECT 1 FROM scholar_topics st WHERE st.scholar_id=a.scholar_id AND st.topic_id=ANY(p.topics)
  )
), publications AS MATERIALIZED (
  SELECT DISTINCT m.institution_id,m.cell_id,m.scholar_id,au.paper_id FROM members m
  JOIN authorships au ON au.scholar_id=m.scholar_id
  JOIN paper_institutions pi ON pi.paper_id=au.paper_id AND pi.institution_id=m.institution_id
  CROSS JOIN params p
  WHERE cardinality(p.topics)=0 OR EXISTS(
    SELECT 1 FROM paper_topics pt WHERE pt.paper_id=au.paper_id AND pt.topic_id=ANY(p.topics)
  )
), dynamic_points AS (
  SELECT 'institution'::text kind,c.id,c.name,
    count(DISTINCT m.scholar_id)::int scholar_count,
    count(DISTINCT a.paper_id)::int paper_count,1::int institution_count,
    ST_X(c.geom) lng,ST_Y(c.geom) lat,c.geom
  FROM candidates c JOIN members m ON m.institution_id=c.id
  LEFT JOIN publications a ON a.institution_id=c.id AND a.scholar_id=m.scholar_id
  WHERE z>=6 GROUP BY c.id,c.name,c.geom
  UNION ALL
  SELECT 'cluster'::text kind,c.cell_id id,'Research cluster'::text name,
    count(DISTINCT m.scholar_id)::int scholar_count,
    count(DISTINCT a.paper_id)::int paper_count,
    count(DISTINCT c.id)::int institution_count,
    ST_X(ST_Centroid(ST_Collect(c.hgeom))) lng,
    ST_Y(ST_Centroid(ST_Collect(c.hgeom))) lat,ST_Centroid(ST_Collect(c.hgeom)) geom
  FROM candidates c JOIN members m ON m.institution_id=c.id
  LEFT JOIN publications a ON a.institution_id=c.id AND a.scholar_id=m.scholar_id
  WHERE z<6 GROUP BY c.cell_id
), features AS (
  SELECT * FROM fast_aggregates UNION ALL SELECT * FROM dynamic_points
), mvt AS (
  SELECT f.kind,f.id,f.name,f.scholar_count,f.paper_count,f.institution_count,f.lng,f.lat,
    ST_AsMVTGeom(ST_Transform(f.geom,3857),p.bounds,4096,64,true) geom
  FROM features f CROSS JOIN params p
)
SELECT coalesce(ST_AsMVT(mvt,'atlas',4096,'geom'),'\x'::bytea) FROM mvt;
$$;
COMMENT ON FUNCTION public.atlas(integer,integer,integer,json) IS
'{"description":"PrivacyAtlas institution and H3 LOD points; source layer atlas","minzoom":0,"maxzoom":14,"bounds":[-180,-85,180,85],"vector_layers":[{"id":"atlas","fields":{"id":"String","kind":"String","name":"String","scholar_count":"Number","paper_count":"Number","institution_count":"Number"}}]}';
