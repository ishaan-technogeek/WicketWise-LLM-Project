"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useDashboardContext } from "@/contexts/dashboard-context";

export const PastQueries = () => {
  const { queries, hydrated } = useDashboardContext();

  return (
    <Card>
      <CardHeader>
        <CardTitle asChild>
          <h2>
            <span aria-hidden="true">📜 </span>
            Past Queries
          </h2>
        </CardTitle>
      </CardHeader>
      <CardContent>
        {!hydrated ? (
          <p className="text-muted-foreground">Loading past queries...</p>
        ) : queries.length === 0 ? (
          <p>No past queries yet.</p>
        ) : (
          <ul>
            {queries.map((query, index) => (
              <li key={index} className="mb-4">
                <p className="font-semibold">{query.query}</p>
                <p className="whitespace-pre-wrap">{query.response}</p>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
};
