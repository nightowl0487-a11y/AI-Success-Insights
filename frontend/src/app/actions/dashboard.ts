/**
 * Dashboard Server Actions
 * Secure server-side API calls that never expose backend URL to browser
 *
 * These actions run on the Next.js server and proxy requests to FastAPI backend
 */

"use server";

import { revalidatePath } from "next/cache";
import type { Account, PortfolioMetrics, PortfolioInsight } from "@/models";

// ✅ Server-side only - never exposed to browser!
const BACKEND_API_URL = process.env.BACKEND_API_URL || "http://localhost:8000";

/**
 * Get Portfolio Metrics
 * Fetches portfolio summary with caching
 */
export async function getPortfolioMetrics(): Promise<PortfolioMetrics> {
  try {
    const response = await fetch(`${BACKEND_API_URL}/portfolio/summary`, {
      headers: {
        "Content-Type": "application/json",
      },
      // Cache for 60 seconds to improve performance
      next: { revalidate: 60 },
    });

    if (!response.ok) {
      const error = await response
        .json()
        .catch(() => ({ detail: "Unknown error" }));
      throw new Error(error.detail || "Failed to fetch portfolio metrics");
    }

    return await response.json();
  } catch (error) {
    console.error("Portfolio metrics fetch error:", error);
    throw new Error(
      error instanceof Error
        ? error.message
        : "Failed to fetch portfolio metrics"
    );
  }
}

/**
 * Generate Portfolio Insight
 * Calls OpenAI to generate AI insights - expensive operation
 * TODO: Add rate limiting to prevent abuse
 */
export async function generatePortfolioInsight() {
  try {
    // TODO: Add authentication check
    // const session = await getServerSession()
    // if (!session) {
    //   return { success: false, error: 'Unauthorized' }
    // }

    // TODO: Add rate limiting
    // await checkRateLimit(session.userId, 'portfolio-insight', { max: 10, window: '1d' })

    const response = await fetch(`${BACKEND_API_URL}/insights/portfolio`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
    });

    if (!response.ok) {
      const error = await response
        .json()
        .catch(() => ({ detail: "Unknown error" }));
      throw new Error(error.detail || "Failed to generate insights");
    }

    const data: PortfolioInsight = await response.json();

    // Revalidate dashboard cache to show new insights
    revalidatePath("/dashboard");

    return { success: true, data };
  } catch (error) {
    console.error("Portfolio insight generation error:", error);
    return {
      success: false,
      error:
        error instanceof Error ? error.message : "Failed to generate insights",
    };
  }
}

/**
 * Get Accounts with Filters
 * Fetches paginated accounts list with optional filters
 */
export async function getAccounts(params?: {
  skip?: number;
  limit?: number;
  segment?: string;
  health_bucket?: string;
}) {
  try {
    // The FastAPI endpoint uses page/page_size (max 100), not skip/limit.
    // Fetch subsequent pages when the caller asks for more than one page.
    const requestedLimit = Math.max(1, params?.limit ?? 100);
    const pageSize = Math.min(requestedLimit, 100);
    const requestedSkip = Math.max(0, params?.skip ?? 0);
    let page = Math.floor(requestedSkip / pageSize) + 1;
    const offsetInFirstPage = requestedSkip % pageSize;
    let total = 0;
    const accounts: Account[] = [];

    while (accounts.length < requestedLimit) {
      const queryParams = new URLSearchParams({
        page: page.toString(),
        page_size: pageSize.toString(),
      });
      if (params?.segment) queryParams.set("segment", params.segment);
      if (params?.health_bucket) queryParams.set("bucket", params.health_bucket);

      const response = await fetch(
        `${BACKEND_API_URL}/accounts?${queryParams.toString()}`,
        {
          headers: { "Content-Type": "application/json" },
          next: { revalidate: 30 },
        }
      );

      if (!response.ok) {
        const error = await response
          .json()
          .catch(() => ({ detail: "Unknown error" }));
        throw new Error(error.detail || "Failed to fetch accounts");
      }

      const result = await response.json();
      total = result.total;
      const pageAccounts = Array.isArray(result.accounts) ? result.accounts : [];
      accounts.push(...(page === Math.floor(requestedSkip / pageSize) + 1
        ? pageAccounts.slice(offsetInFirstPage)
        : pageAccounts));

      if (
        pageAccounts.length === 0 ||
        page * pageSize >= total ||
        accounts.length >= requestedLimit
      ) {
        break;
      }
      page += 1;
    }

    return { accounts: accounts.slice(0, requestedLimit), total };
  } catch (error) {
    console.error("Accounts fetch error:", error);
    throw new Error(
      error instanceof Error ? error.message : "Failed to fetch accounts"
    );
  }
}
