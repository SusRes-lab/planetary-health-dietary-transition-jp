SELECT p.name AS activity, l.code AS region, p.ref_id AS activity_id, f.name AS flow, f.flow_type, u.name AS unit,
e.is_input, e.resulting_amount_value AS amount, e.resulting_amount_formula AS formula, e.description AS comment,
p.f_quantitative_reference AS ref_exchange, e.id AS exchange, e.f_default_provider AS provider_id, pl.code AS provider_region
FROM tbl_processes p JOIN tbl_locations l ON l.id=p.f_location
JOIN tbl_exchanges e ON p.id=e.f_owner JOIN tbl_flows f ON f.id=e.f_flow JOIN tbl_units u ON u.id=e.f_unit
LEFT JOIN tbl_processes pp ON pp.id=e.f_default_provider LEFT JOIN tbl_locations pl ON pl.id=pp.f_location
WHERE p.name LIKE 'soybean production%' OR p.name LIKE 'maize grain production%'
OR p.name LIKE 'wheat grain production%' OR p.name LIKE 'barley grain production%'
OR p.name LIKE 'sorghum grain production%' OR p.name LIKE 'sorghum production%'
OR (p.name LIKE '%soybean%' AND (p.name LIKE '%market%' OR p.name LIKE '%processing%' OR p.name LIKE '%meal%'))
OR p.name LIKE '%feed ration%' OR p.name LIKE 'hay production |%' OR p.name LIKE 'maize silage production |%'
OR p.name LIKE 'market%maize grain%' OR p.name LIKE 'market%wheat grain%'
ORDER BY p.name,l.code,p.ref_id,e.is_input DESC,f.name
