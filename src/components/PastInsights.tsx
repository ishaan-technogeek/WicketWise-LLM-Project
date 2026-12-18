"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useDashboardContext } from "@/contexts/dashboard-context";

export const PastInsights = () => {
  const { insights, hydrated } = useDashboardContext();

  return (
    <Card>
      <CardHeader>
        <CardTitle asChild>
          <h2>
            <span aria-hidden="true">📁 </span>
            Past Insights
          </h2>
        </CardTitle>
      </CardHeader>
      <CardContent>
        {/* Saved results are prose written by the backend, so every type renders as text. The
            old comparison branch tried to parse that prose as JSON, threw every single time and
            showed "Error rendering comparison." instead (fe-13). */}
        {!hydrated ? (
          <p className="text-muted-foreground">Loading saved insights...</p>
        ) : insights.length === 0 ? (
          <p>No saved insights yet.</p>
        ) : (
          <ul>
            {insights.map((insight, index) => (
              <li key={index} className="mb-4">
                <p className="font-semibold">{insight.query}</p>
                <p className="whitespace-pre-wrap">{insight.result}</p>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
};
