-- =====================================================================
-- 20261223_pin_search_path.sql
--
-- Durcissement : épingle search_path sur toutes les fonctions SECURITY
-- DEFINER du projet (bonne pratique Supabase : évite qu'un objet créé
-- dans un schéma prioritaire détourne un appel interne).
--
-- Changement de MÉTADONNÉE uniquement (ALTER FUNCTION ... SET) :
--   * aucune ligne de users / rapports / photos n'est lue, écrite ou
--     supprimée ;
--   * aucun verrou sur les tables ;
--   * tous les corps de fonctions référencent déjà public.* et auth.*
--     de façon qualifiée (vérifié), donc le comportement ne change pas.
-- Idempotent : ré-exécutable sans effet de bord.
-- =====================================================================
BEGIN;

DO $$
DECLARE
  f record;
BEGIN
  FOR f IN
    SELECT p.oid, n.nspname, p.proname,
           pg_get_function_identity_arguments(p.oid) AS args
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.prosecdef                                    -- SECURITY DEFINER
      AND (p.proconfig IS NULL OR NOT EXISTS (           -- pas déjà épinglé
        SELECT 1 FROM unnest(coalesce(p.proconfig, '{}'::text[])) c
        WHERE c LIKE 'search_path=%'))
  LOOP
    BEGIN
      EXECUTE format('ALTER FUNCTION %I.%I(%s) SET search_path = public, auth, pg_temp',
                     f.nspname, f.proname, f.args);
      RAISE NOTICE 'search_path épinglé : %.%(%)', f.nspname, f.proname, f.args;
    EXCEPTION WHEN OTHERS THEN
      RAISE NOTICE 'échec sur %.%(%) : %', f.nspname, f.proname, f.args, SQLERRM;
    END;
  END LOOP;
END $$;

COMMIT;
