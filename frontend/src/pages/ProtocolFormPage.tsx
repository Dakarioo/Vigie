import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";

import { api, unwrap } from "../api/client";
import { queries } from "../api/queries";
import { EmptyState, QueryView } from "../components/states";
import { useToast } from "../components/Toast";
import { ButtonLink, PageHeader } from "../components/ui";
import { ProtocolForm } from "../features/protocols/ProtocolForm";
import { useFilters } from "../hooks/useFilters";

function useSaved(message: string) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const toast = useToast();
  return (id: string) => {
    toast(message);
    void client.invalidateQueries();
    void navigate(`/protocoles?protocole=${id}`);
  };
}

const Breadcrumb = () => (
  <p className="breadcrumb">
    <Link to="/protocoles">Protocoles</Link>
  </p>
);

export function NewProtocolPage() {
  const protocols = useQuery(queries.protocols());
  const { get } = useFilters();
  const onSaved = useSaved("Protocole créé. Attribuez-le à une source pour qu'il s'applique.");
  return (
    <>
      <Breadcrumb />
      <PageHeader
        title="Nouveau protocole"
        intro="Ne remplissez que ce qui doit différer de la base choisie."
      />
      <QueryView query={protocols}>
        {(items) => (
          <ProtocolForm
            protocols={items}
            parent={get("modele", "complet")}
            save={(body) => unwrap(api.POST("/api/v1/protocols", { body }))}
            onSaved={onSaved}
          />
        )}
      </QueryView>
    </>
  );
}

export function EditProtocolPage() {
  const { id = "" } = useParams();
  const protocols = useQuery(queries.protocols());
  const onSaved = useSaved("Protocole modifié. Il s'applique dès la prochaine vérification.");
  return (
    <>
      <Breadcrumb />
      <PageHeader title="Modifier le protocole" />
      <QueryView query={protocols}>
        {(items) => {
          const protocol = items.find((item) => item.effective.id === id && !item.builtin);
          return protocol ? (
            <ProtocolForm
              key={protocol.updated_at}
              initial={protocol}
              protocols={items}
              parent=""
              save={(body) =>
                unwrap(
                  api.PUT("/api/v1/protocols/{protocol_id}", {
                    params: { path: { protocol_id: id } },
                    body,
                  }),
                )
              }
              onSaved={onSaved}
            />
          ) : (
            <EmptyState
              image="navigation-interrompue"
              title="Ce protocole ne peut pas être modifié"
              actions={<ButtonLink to="/protocoles">Voir les protocoles</ButtonLink>}
            >
              <p>Il n'existe pas, ou il s'agit d'un protocole prédéfini.</p>
            </EmptyState>
          );
        }}
      </QueryView>
    </>
  );
}
