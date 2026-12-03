CREATE OR REPLACE FUNCTION refresh_h3_aggregates() RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
  -- Refresh is an explicit batch operation; users see one committed version.
  DELETE FROM h3_aggregates;
  INSERT INTO h3_aggregates(resolution,cell_id,topic_id,geom,scholar_count,paper_count,institution_count)
  WITH membership AS (
    SELECT DISTINCT h.resolution,h.cell_id,h.geom,a.institution_id,a.scholar_id,'all'::text topic_id
    FROM h3_cells h JOIN affiliations a USING(institution_id)
    WHERE a.end_year IS NULL
    UNION ALL
    SELECT DISTINCT h.resolution,h.cell_id,h.geom,a.institution_id,a.scholar_id,t.topic_id
    FROM h3_cells h JOIN affiliations a USING(institution_id)
    JOIN scholar_topics t USING(scholar_id) WHERE a.end_year IS NULL
  )
  SELECT m.resolution,m.cell_id,m.topic_id,
    ST_Centroid(ST_Collect(m.geom)),count(DISTINCT m.scholar_id),
    count(DISTINCT au.paper_id) FILTER (
      WHERE pi.paper_id IS NOT NULL AND (m.topic_id='all' OR EXISTS (
        SELECT 1 FROM paper_topics pt WHERE pt.paper_id=au.paper_id AND pt.topic_id=m.topic_id
      ))
    ),count(DISTINCT m.institution_id)
  FROM membership m
  LEFT JOIN authorships au ON au.scholar_id=m.scholar_id
  LEFT JOIN paper_institutions pi ON pi.paper_id=au.paper_id AND pi.institution_id=m.institution_id
  GROUP BY m.resolution,m.cell_id,m.topic_id;
END; $$;
