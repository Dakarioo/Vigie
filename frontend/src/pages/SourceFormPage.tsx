import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";

import { api, unwrap } from "../api/client";
import { queries } from "../api/queries";
import { defaults } from "../app/labels";
import { QueryView } from "../components/states";
import { useToast } from "../components/Toast";
import { PageHeader } from "../components/ui";
import { SourceForm } from "../features/sources/SourceForm";

function useForm() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const protocols = useQuery(queries.protocols());
  const info = useQuery(queries.info());
  return {
    protocols,
    defaultTimeout: info.data?.default_timeout_seconds ?? 10,
    done: (id: string) => {
      void client.invalidateQueries();
      void navigate(`/sources/${id}`);
    },
  };
}

export function NewSourcePage() {
  const { protocols, defaultTimeout, done } = useForm();
  const toast = useToast();
  return (
    <>
      <p className="breadcrumb">
        <Link to="/sources">Sources</Link>
      </p>
      <PageHeader
        title="Nouvelle source"
        intro={`Testez l'adresse avant d'enregistrer. Une source est vérifiée toutes les ${defaults.intervalSeconds / 60} minutes par défaut, seulement quand la surveillance est démarrée.`}
      />
      <QueryView query={protocols}>
        {(items) => (
          <SourceForm
            protocols={items}
            defaultTimeout={defaultTimeout}
            save={(body) => unwrap(api.POST("/api/v1/sources", { body }))}
            onSaved={(id) => {
              toast("Source enregistrée. Elle n'a pas encore été vérifiée.", "info");
              done(id);
            }}
            cancelTo="/sources"
          />
        )}
      </QueryView>
    </>
  );
}

export function EditSourcePage() {
  const { id = "" } = useParams();
  const source = useQuery(queries.source(id));
  const { protocols, defaultTimeout, done } = useForm();
  const toast = useToast();
  return (
    <>
      <p className="breadcrumb">
        <Link to="/sources">Sources</Link> /{" "}
        <Link to={`/sources/${id}`}>{source.data?.source.name ?? id}</Link>
      </p>
      <PageHeader
        title="Modifier la source"
        intro="L'historique est conservé. Les nouveaux réglages s'appliquent dès la prochaine vérification."
      />
      <QueryView query={source}>
        {(detail) =>
          protocols.data && (
            <SourceForm
              key={detail.source.updated_at}
              initial={detail.config}
              protocols={protocols.data}
              defaultTimeout={defaultTimeout}
              save={(body) =>
                unwrap(
                  api.PUT("/api/v1/sources/{source_id}", {
                    params: { path: { source_id: id } },
                    body,
                  }),
                )
              }
              onSaved={(saved) => {
                toast("Modifications enregistrées.");
                done(saved);
              }}
              cancelTo={`/sources/${id}`}
            />
          )
        }
      </QueryView>
    </>
  );
}
