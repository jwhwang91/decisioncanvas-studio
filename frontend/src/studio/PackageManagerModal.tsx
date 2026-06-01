import React, { useEffect, useState } from "react";
import {
  fetchPackages,
  fetchAvailablePackages,
  installPackage,
  uninstallPackage,
} from "@/lib/api";
import { WorkflowPackageInfo, AvailablePackageInfo, PackageTemplateInfo } from "@/types/workflow";

interface Props {
  onClose: () => void;
  onLoadTemplate: (templateId: string) => void;
  onPackageChanged: () => void;
}

const styles: Record<string, React.CSSProperties> = {
  overlay: {
    position: "fixed",
    inset: 0,
    background: "rgba(0,0,0,0.7)",
    zIndex: 1000,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
  },
  card: {
    background: "#0f1623",
    border: "1px solid #263244",
    borderRadius: 8,
    padding: 24,
    width: "100%",
    maxWidth: 640,
    maxHeight: "80vh",
    display: "flex",
    flexDirection: "column",
    gap: 0,
    color: "#e2e8f0",
    fontFamily: "inherit",
  },
  header: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 20,
  },
  title: {
    fontSize: 18,
    fontWeight: 600,
    color: "#e2e8f0",
    margin: 0,
  },
  closeBtn: {
    background: "none",
    border: "none",
    color: "#94a3b8",
    fontSize: 20,
    cursor: "pointer",
    padding: "2px 6px",
    borderRadius: 4,
    lineHeight: 1,
  },
  body: {
    overflowY: "auto",
    flex: 1,
    display: "flex",
    flexDirection: "column",
    gap: 24,
  },
  sectionTitle: {
    fontSize: 13,
    fontWeight: 600,
    color: "#64748b",
    textTransform: "uppercase",
    letterSpacing: "0.06em",
    marginBottom: 10,
  },
  packageRow: {
    background: "#1a2538",
    border: "1px solid #263244",
    borderRadius: 6,
    padding: "12px 14px",
    marginBottom: 8,
    display: "flex",
    flexDirection: "column",
    gap: 6,
  },
  rowTop: {
    display: "flex",
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: 12,
  },
  nameBlock: {
    display: "flex",
    flexDirection: "column",
    gap: 2,
    flex: 1,
  },
  pkgName: {
    fontSize: 14,
    fontWeight: 600,
    color: "#e2e8f0",
  },
  pkgVersion: {
    fontSize: 12,
    color: "#64748b",
  },
  pkgDesc: {
    fontSize: 12,
    color: "#94a3b8",
    marginTop: 2,
  },
  actionsBlock: {
    display: "flex",
    flexDirection: "column",
    alignItems: "flex-end",
    gap: 6,
    flexShrink: 0,
  },
  btnPrimary: {
    background: "#3b82f6",
    color: "#fff",
    border: "none",
    borderRadius: 4,
    padding: "5px 12px",
    fontSize: 12,
    fontWeight: 500,
    cursor: "pointer",
    whiteSpace: "nowrap" as const,
  },
  btnDanger: {
    background: "transparent",
    color: "#f87171",
    border: "1px solid #f87171",
    borderRadius: 4,
    padding: "4px 11px",
    fontSize: 12,
    fontWeight: 500,
    cursor: "pointer",
    whiteSpace: "nowrap" as const,
  },
  btnSecondary: {
    background: "transparent",
    color: "#94a3b8",
    border: "1px solid #334155",
    borderRadius: 4,
    padding: "3px 9px",
    fontSize: 11,
    cursor: "pointer",
    whiteSpace: "nowrap" as const,
  },
  btnDisabled: {
    opacity: 0.45,
    cursor: "not-allowed",
  },
  templatesRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    gap: 6,
    marginTop: 4,
  },
  templateLabel: {
    fontSize: 11,
    color: "#64748b",
    alignSelf: "center",
    marginRight: 2,
  },
  errorText: {
    fontSize: 12,
    color: "#f87171",
    marginTop: 4,
  },
  spinner: {
    display: "inline-block",
    width: 14,
    height: 14,
    border: "2px solid #334155",
    borderTopColor: "#3b82f6",
    borderRadius: "50%",
    animation: "spin 0.7s linear infinite",
    verticalAlign: "middle",
    marginRight: 6,
  },
  globalSpinnerWrap: {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    padding: 40,
    color: "#64748b",
    fontSize: 13,
  },
  emptyText: {
    fontSize: 13,
    color: "#475569",
    padding: "10px 0",
  },
  builtinBadge: {
    fontSize: 10,
    color: "#64748b",
    border: "1px solid #334155",
    borderRadius: 3,
    padding: "1px 5px",
    marginLeft: 6,
    verticalAlign: "middle",
  },
};

function Spinner() {
  return (
    <>
      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
      <span style={styles.spinner} />
    </>
  );
}

export default function PackageManagerModal({
  onClose,
  onLoadTemplate,
  onPackageChanged,
}: Props) {
  const [installed, setInstalled] = useState<WorkflowPackageInfo[]>([]);
  const [available, setAvailable] = useState<AvailablePackageInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionInProgress, setActionInProgress] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function load() {
    setLoading(true);
    setErrors({});
    try {
      const [inst, avail] = await Promise.all([
        fetchPackages(),
        fetchAvailablePackages(),
      ]);
      setInstalled(inst);
      setAvailable(avail);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e);
      setErrors({ _load: msg });
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleInstall(id: string) {
    setActionInProgress(id);
    setErrors((prev) => ({ ...prev, [id]: "" }));
    try {
      await installPackage(id);
      await load();
      onPackageChanged();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e);
      setErrors((prev) => ({ ...prev, [id]: msg }));
    } finally {
      setActionInProgress(null);
    }
  }

  async function handleUninstall(id: string) {
    setActionInProgress(id);
    setErrors((prev) => ({ ...prev, [id]: "" }));
    try {
      await uninstallPackage(id);
      await load();
      onPackageChanged();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e);
      setErrors((prev) => ({ ...prev, [id]: msg }));
    } finally {
      setActionInProgress(null);
    }
  }

  return (
    <div style={styles.overlay} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div style={styles.card}>
        <div style={styles.header}>
          <h2 style={styles.title}>Package Manager</h2>
          <button style={styles.closeBtn} onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <div style={styles.body}>
          {loading ? (
            <div style={styles.globalSpinnerWrap}>
              <Spinner />
              Loading packages…
            </div>
          ) : (
            <>
              {errors._load && (
                <div style={styles.errorText}>{errors._load}</div>
              )}

              {/* Installed section */}
              <div>
                <div style={styles.sectionTitle}>Installed</div>
                {installed.length === 0 ? (
                  <div style={styles.emptyText}>No packages installed.</div>
                ) : (
                  installed.map((pkg) => {
                    const inProgress = actionInProgress === pkg.id;
                    const templates: PackageTemplateInfo[] = pkg.templates ?? [];
                    return (
                      <div key={pkg.id} style={styles.packageRow}>
                        <div style={styles.rowTop}>
                          <div style={styles.nameBlock}>
                            <span style={styles.pkgName}>
                              {pkg.name}
                              {pkg.built_in && (
                                <span style={styles.builtinBadge}>built-in</span>
                              )}
                            </span>
                            <span style={styles.pkgVersion}>v{pkg.version}</span>
                            {pkg.description && (
                              <span style={styles.pkgDesc}>{pkg.description}</span>
                            )}
                          </div>
                          <div style={styles.actionsBlock}>
                            {!pkg.built_in && (
                              <button
                                style={{
                                  ...styles.btnDanger,
                                  ...(inProgress ? styles.btnDisabled : {}),
                                }}
                                disabled={inProgress}
                                onClick={() => handleUninstall(pkg.id)}
                              >
                                {inProgress ? <Spinner /> : null}
                                Uninstall
                              </button>
                            )}
                          </div>
                        </div>
                        {errors[pkg.id] && (
                          <div style={styles.errorText}>{errors[pkg.id]}</div>
                        )}
                        {templates.length > 0 && (
                          <div style={styles.templatesRow}>
                            <span style={styles.templateLabel}>Templates:</span>
                            {templates.map((t) => (
                              <button
                                key={t.id}
                                style={styles.btnSecondary}
                                onClick={() => onLoadTemplate(t.id)}
                              >
                                {t.name}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>

              {/* Available section */}
              <div>
                <div style={styles.sectionTitle}>Available to Install</div>
                {available.length === 0 ? (
                  <div style={styles.emptyText}>No additional packages available.</div>
                ) : (
                  available.map((pkg) => {
                    const inProgress = actionInProgress === pkg.id;
                    return (
                      <div key={pkg.id} style={styles.packageRow}>
                        <div style={styles.rowTop}>
                          <div style={styles.nameBlock}>
                            <span style={styles.pkgName}>{pkg.name}</span>
                            <span style={styles.pkgVersion}>v{pkg.version}</span>
                            {pkg.description && (
                              <span style={styles.pkgDesc}>{pkg.description}</span>
                            )}
                          </div>
                          <div style={styles.actionsBlock}>
                            <button
                              style={{
                                ...styles.btnPrimary,
                                ...(inProgress ? styles.btnDisabled : {}),
                              }}
                              disabled={inProgress}
                              onClick={() => handleInstall(pkg.id)}
                            >
                              {inProgress ? <Spinner /> : null}
                              Install
                            </button>
                          </div>
                        </div>
                        {errors[pkg.id] && (
                          <div style={styles.errorText}>{errors[pkg.id]}</div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
